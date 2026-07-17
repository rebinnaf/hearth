"""Stage-2 audit: verify a shipped LeRobot-v3 dataset, episode by episode.

Independent re-verification of the final artifact (plan 1 Part A, check
catalog C1-C6 in markdowns/plan1a-requirements-and-steps.md): tensor sanity,
teleports, index integrity, video health, label heuristics, params sidecar.
Writes <dataset>/audit_report.json next to params.parquet; the viewer and
dataset card read the summary from there.

Runs anywhere with pandas + pyarrow + numpy + ffmpeg — deliberately NO
lerobot import (works on the Intel Mac where lerobot can't install).

    ~/.venvs/hearth-lerobot/bin/python -m hearth.data.audit_dataset \
        --dataset datasets/hearth-lift-cup-demo-v2

Label checks here are a proxy: the shipped parquet has no cup pose
(privileged, intermediates-only), so success labels are sanity-checked from
the gripper/finger streams. Full label re-verification lives in the
stage-1 intermediates audit.
"""

import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

from hearth.data.audit_common import (
    FAILURE_MODES,
    AuditCfg,
    episode_record,
    flag,
    make_report,
    write_report,
)

STATE_DIM, ACTION_DIM = 16, 8
FINGERS = slice(7, 9)
STATE_QUAT = slice(12, 16)
ACT_QUAT = slice(3, 7)
EE_POS = slice(9, 12)
JOINTS = slice(0, 7)
ACT_GRIP = 7


def ffprobe_frames(path: Path) -> int:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets",
         "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(path)],
        check=True, capture_output=True, text=True,
    )
    return int(out.stdout.strip())


def decode_rgb(path: Path, t0: float, t1: float, h: int, w: int) -> np.ndarray:
    """Decode one episode's segment to (T, H, W, 3) uint8."""
    out = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", str(t0), "-to", str(t1), "-i", str(path),
         "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"],
        check=True, capture_output=True,
    )
    buf = np.frombuffer(out.stdout, dtype=np.uint8)
    return buf[: (len(buf) // (h * w * 3)) * h * w * 3].reshape(-1, h, w, 3)


def check_tensors(state: np.ndarray, action: np.ndarray, cfg: AuditCfg) -> list[dict]:
    flags = []
    if state.ndim != 2 or state.shape[1] != STATE_DIM:
        return [flag("state_dim", f"shape {state.shape}")]
    if action.ndim != 2 or action.shape[1] != ACTION_DIM:
        return [flag("action_dim", f"shape {action.shape}")]
    if not np.isfinite(state).all():
        bad = int(np.argwhere(~np.isfinite(state))[0][0])
        flags.append(flag("nan_state", f"first at t={bad}"))
    if not np.isfinite(action).all():
        bad = int(np.argwhere(~np.isfinite(action))[0][0])
        flags.append(flag("nan_action", f"first at t={bad}"))
    if flags:  # norms/deltas are meaningless with NaNs present
        return flags
    for name, q in (("state ee_quat", state[:, STATE_QUAT]), ("action quat", action[:, ACT_QUAT])):
        err = np.abs(np.linalg.norm(q, axis=1) - 1.0).max()
        if err > cfg.quat_norm_tol:
            flags.append(flag("quat_norm", f"{name} off by {err:.4f}"))
    grip_err = np.abs(np.abs(action[:, ACT_GRIP]) - 1.0).max()
    if grip_err > cfg.gripper_cmd_tol:
        flags.append(flag("gripper_range", f"|cmd| off {grip_err:.4f}"))
    return flags


def check_teleport(state: np.ndarray, cfg: AuditCfg, observed: dict) -> list[dict]:
    flags = []
    dj = np.abs(np.diff(state[:, JOINTS], axis=0)).max(axis=1)
    de = np.linalg.norm(np.diff(state[:, EE_POS], axis=0), axis=1)
    observed["max_joint_step_rad"] = max(observed.get("max_joint_step_rad", 0.0), float(dj.max()))
    observed["max_ee_step_m"] = max(observed.get("max_ee_step_m", 0.0), float(de.max()))
    if dj.max() > cfg.max_joint_step_rad:
        flags.append(flag("teleport_joint", f"{dj.max():.3f} rad at t={int(dj.argmax())}"))
    if de.max() > cfg.max_ee_step_m:
        flags.append(flag("teleport_ee", f"{de.max():.3f} m at t={int(de.argmax())}"))
    return flags


def check_indices(frames: pd.DataFrame, row: pd.Series, cfg: AuditCfg,
                  state: np.ndarray, action: np.ndarray) -> list[dict]:
    flags = []
    fi = frames["frame_index"].to_numpy()
    if not np.array_equal(fi, np.arange(len(fi))):
        flags.append(flag("frame_index_gap", "frame_index not contiguous from 0"))
    if len(frames) != int(row["length"]):
        flags.append(flag("length_mismatch", f"{len(frames)} frames vs meta length {row['length']}"))
    gi = frames["index"].to_numpy()
    lo, hi = int(row["dataset_from_index"]), int(row["dataset_to_index"])
    if not (len(gi) == hi - lo and gi[0] == lo and np.array_equal(gi, np.arange(lo, hi))):
        flags.append(flag("index_range", f"global index != [{lo},{hi})"))
    # precomputed per-episode stats must envelope the actual data
    for feat, arr in (("observation.state", state), ("action", action)):
        smin, smax = row.get(f"stats/{feat}/min"), row.get(f"stats/{feat}/max")
        if smin is None or smax is None:
            continue
        lo_err = float((np.asarray(smin, dtype=np.float64) - arr.min(axis=0)).max())
        hi_err = float((arr.max(axis=0) - np.asarray(smax, dtype=np.float64)).max())
        if max(lo_err, hi_err) > cfg.stats_tol:
            flags.append(flag("stats_envelope", f"{feat} off by {max(lo_err, hi_err):.2e}"))
    return flags


def check_video(rgb: np.ndarray, expected: int, cam: str, cfg: AuditCfg, observed: dict) -> list[dict]:
    flags = []
    if abs(len(rgb) - expected) > cfg.frame_count_tol:
        flags.append(flag("video_short", f"{cam}: decoded {len(rgb)} vs expected {expected}"))
    if len(rgb) == 0:
        return flags
    luma = rgb.mean(axis=(1, 2, 3))
    black_frac = float((luma < cfg.black_luma_max).mean())
    if black_frac > cfg.black_frac_reject:
        flags.append(flag("video_black", f"{cam}: {black_frac:.0%} frames below luma {cfg.black_luma_max}"))
    mad = np.abs(np.diff(rgb.astype(np.int16), axis=0)).mean(axis=(1, 2, 3))
    frozen_frac = float((mad < cfg.frozen_mad_max).mean()) if len(mad) else 0.0
    observed["max_frozen_frac"] = max(observed.get("max_frozen_frac", 0.0), frozen_frac)
    observed["min_mean_luma"] = min(observed.get("min_mean_luma", 255.0), float(luma.mean()))
    if frozen_frac > cfg.frozen_frac_reject:
        flags.append(flag("video_frozen", f"{cam}: {frozen_frac:.0%} identical consecutive frames"))
    elif frozen_frac > cfg.frozen_frac_warn:
        flags.append(flag("video_static_warn", f"{cam}: {frozen_frac:.0%} identical consecutive frames"))
    return flags


def check_labels(state: np.ndarray, action: np.ndarray, success, cfg: AuditCfg) -> list[dict]:
    if success is not True:  # heuristics only sanity-check positive labels
        return []
    flags = []
    gap = state[:, FINGERS].sum(axis=1)
    closed_cmd = action[:, ACT_GRIP] < 0
    open_ref = float(gap[:5].mean())  # episode starts in HOME with gripper open
    held_at_end = (
        bool(closed_cmd[-1])
        and cfg.min_finger_gap < gap[-1] < open_ref - cfg.open_gap_margin
    )
    if not held_at_end:
        flags.append(flag("label_open_at_end",
                          f"success episode ends gap={gap[-1]:.4f} (open ref {open_ref:.4f}), "
                          f"closed_cmd={bool(closed_cmd[-1])}"))
    if np.any(closed_cmd[:-1] & ~closed_cmd[1:]):
        t = int(np.flatnonzero(closed_cmd[:-1] & ~closed_cmd[1:])[0]) + 1
        flags.append(flag("label_release_before_end", f"gripper reopened at t={t}"))
    return flags


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=str, required=True)
    parser.add_argument("--episodes", type=int, default=None, help="only first N episodes (dev)")
    parser.add_argument("--no_video", action="store_true", help="skip C4 decode (quick pass)")
    parser.add_argument("--dry_run", action="store_true", help="print only, don't write audit_report.json")
    args = parser.parse_args()
    cfg = AuditCfg()

    ds = Path(args.dataset)
    info = json.loads((ds / "meta" / "info.json").read_text())
    meta = pd.concat(
        [pd.read_parquet(f) for f in sorted((ds / "meta" / "episodes").rglob("*.parquet"))],
        ignore_index=True,
    )
    cams = [k.removeprefix("observation.images.") for k in info["features"] if k.startswith("observation.images.")]
    vshape = next((v["shape"] for k, v in info["features"].items() if k.startswith("observation.images.")), None)
    h, w = (vshape[0], vshape[1]) if vshape else (None, None)

    params_file = ds / "params.parquet"
    params = pd.read_parquet(params_file) if params_file.exists() else None
    success_by_ep = (
        dict(zip(params["episode_index"], params["success"]))
        if params is not None and "success" in params.columns
        else {}
    )

    checks_run = ["C1_tensors", "C2_teleport", "C3_indices"]
    checks_skipped = []
    if args.no_video:
        checks_skipped.append({"check": "C4_video", "reason": "--no_video"})
    else:
        checks_run.append("C4_video")
    if success_by_ep:
        checks_run.append("C5_labels")
    else:
        checks_skipped.append({"check": "C5_labels", "reason": "no params.parquet success column"})

    n = len(meta) if args.episodes is None else min(args.episodes, len(meta))
    observed: dict = {}
    dataset_flags: list[dict] = []
    episodes: list[dict] = []
    expected_video_frames: dict[Path, int] = {}

    # read each data chunk file once, slice per episode
    data_cache: dict[tuple, pd.DataFrame] = {}
    for i in range(n):
        row = meta.iloc[i]
        ep = int(row["episode_index"])
        key = (int(row["data/chunk_index"]), int(row["data/file_index"]))
        if key not in data_cache:
            data_cache[key] = pd.read_parquet(
                ds / "data" / f"chunk-{key[0]:03d}" / f"file-{key[1]:03d}.parquet"
            )
        frames = data_cache[key][data_cache[key].episode_index == ep].sort_values("frame_index")
        state = np.stack(frames["observation.state"].to_numpy()).astype(np.float64)
        action = np.stack(frames["action"].to_numpy()).astype(np.float64)

        flags = check_tensors(state, action, cfg)
        clean = not flags  # teleport/label checks need finite, well-shaped tensors
        if clean:
            flags += check_teleport(state, cfg, observed)
        flags += check_indices(frames, row, cfg, state, action)

        if not args.no_video:
            for cam in cams:
                pre = f"videos/observation.images.{cam}"
                src = (ds / "videos" / f"observation.images.{cam}"
                       / f"chunk-{int(row[f'{pre}/chunk_index']):03d}"
                       / f"file-{int(row[f'{pre}/file_index']):03d}.mp4")
                if not src.exists():
                    flags.append(flag("video_missing", f"{cam}: {src.name}"))
                    continue
                expected_video_frames[src] = expected_video_frames.get(src, 0) + int(row["length"])
                rgb = decode_rgb(src, float(row[f"{pre}/from_timestamp"]),
                                 float(row[f"{pre}/to_timestamp"]), h, w)
                flags += check_video(rgb, int(row["length"]), cam, cfg, observed)

        if clean and ep in success_by_ep:
            flags += check_labels(state, action, bool(success_by_ep[ep]), cfg)

        episodes.append(episode_record(ep, flags))
        if i % 20 == 0:
            print(f"episode {ep} audited ({i + 1}/{n})", flush=True)

    # dataset-level: chunk video packet counts vs summed episode lengths
    for src, expected in expected_video_frames.items():
        got = ffprobe_frames(src)
        if got != expected:
            dataset_flags.append(flag("video_short", f"{src.name}: {got} packets vs {expected} expected"))

    # C6: params sidecar
    if params is not None:
        checks_run.append("C6_params")
        have = set(params["episode_index"])
        missing = [int(r["episode_index"]) for _, r in meta.iloc[:n].iterrows()
                   if int(r["episode_index"]) not in have]
        if missing:
            dataset_flags.append(flag("params_row_missing", f"episodes {missing[:10]}"))
        if "failure_mode" in params.columns:
            bad = set(params["failure_mode"].dropna()) - set(FAILURE_MODES)
            if bad:
                dataset_flags.append(flag("failure_mode_unknown", str(sorted(bad))))
        else:
            checks_skipped.append({"check": "C6_failure_mode", "reason": "column absent (pre-injection schema)"})
        if success_by_ep:
            observed["success_rate"] = round(
                float(np.mean([bool(v) for v in success_by_ep.values()])), 4
            )
    else:
        checks_skipped.append({"check": "C6_params", "reason": "no params.parquet"})

    report = make_report(str(ds), "dataset", cfg, episodes, checks_run, checks_skipped,
                         dataset_flags, observed)
    s = report["summary"]
    print(f"\n=== audit {ds.name}: {s['episodes']} episodes | "
          f"ok {s['ok']} / warn {s['warn']} / reject {s['rejected']} "
          f"(rejection rate {s['rejection_rate']:.1%}) ===")
    print(f"checks run: {', '.join(checks_run)}")
    for sk in checks_skipped:
        print(f"  skipped {sk['check']}: {sk['reason']}")
    for df in dataset_flags:
        print(f"  DATASET {df['severity'].upper()} {df['flag']}: {df['detail']}")
    print(f"observed: {json.dumps(observed)}")
    for e in episodes:
        for f in e["flags"]:
            print(f"  ep{e['episode_index']:05d} {f['severity'].upper():6s} {f['flag']}: {f['detail']}")

    if not args.dry_run:
        out = ds / "audit_report.json"
        write_report(out, report)
        print(f"AUDIT_OK -> {out}")
    else:
        print("AUDIT_OK (dry run, no report written)")


if __name__ == "__main__":
    main()
