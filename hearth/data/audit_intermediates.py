"""Stage-1 audit: recorder intermediates (npz + episodes.jsonl), all episodes.

Runs where the raw recording lives — the instance's `hearth` env or the Mac
venv on synced intermediates. numpy + stdlib only. This is the stage with
privileged signals: when the npz carries cup-pose extras (recorder step 6),
success labels are re-verified with the independent outcome classifier.

Per episode: tensor sanity + teleports (shared checks from audit_common),
raw-frame black/frozen detection, the recorder's stale_frame_frac, both
alignment witnesses generalized from check_alignment.py (which remains the
verbose single-episode deep-dive tool), and the outcome/label cross-check.

Writes <src>/audit.jsonl (one verdict line per episode — consumed by
convert_to_lerobot.py to skip rejects) + <src>/audit_summary.json.

    python -m hearth.data.audit_intermediates --src <record_dir> [--strict]
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np

from hearth.data.audit_common import (
    ACT_GRIP,
    ACT_POS_SLICE,
    FINGERS,
    AuditCfg,
    check_labels,
    check_teleport,
    check_tensors,
    episode_record,
    flag,
    make_report,
    write_report,
)
from hearth.data.outcome import classify_episode, classify_righting_episode


def check_alignment(
    state: np.ndarray,
    action: np.ndarray,
    cfg: AuditCfg,
    controller_state: np.ndarray | None = None,
) -> tuple[list[dict], list[str]]:
    """Both causal witnesses from check_alignment.py, as flags instead of asserts.

    Returns (flags, skipped_witnesses). A witness that has no signal in this
    episode (no close command / arm never left HOME) is skipped, not failed.

    HOME-window detection: when the recording carries controller_state extras,
    the window is exact (state == 0). The jump-detection fallback MISREADS
    speed-jittered episodes (the capped first command never jumps > 2 cm),
    which false-rejected 40/60 episodes in the first mixed run (2026-07-18).
    """
    flags, skipped = [], []

    # witness 1: gripper close cmd at t0 can only move fingers from t0+1 on
    close_steps = np.flatnonzero(action[:, ACT_GRIP] < 0)
    if len(close_steps) == 0:
        skipped.append("gripper")
    else:
        t0 = int(close_steps[0])
        gap = state[:, FINGERS].sum(axis=1)
        open_gap = gap[t0]
        pre = gap[max(0, t0 - 10) : t0 + 1]
        if np.abs(pre - open_gap).max() >= 1e-4:
            flags.append(
                flag(
                    "alignment_gripper",
                    f"fingers moved before/at close cmd (t0={t0}) — actions lag observations",
                )
            )
        else:
            moving = np.flatnonzero(gap < open_gap - 1e-4)
            moving = moving[moving > t0]
            if len(moving) == 0 or moving[0] - t0 > 5:
                lag = int(moving[0] - t0) if len(moving) else None
                flags.append(
                    flag(
                        "alignment_gripper",
                        f"fingers respond {lag} steps after close cmd (t0={t0})",
                    )
                )

    # witness 2: HOME echo — action target == same-step EE pose to float
    # precision while in HOME; the ~1 cm/step HOME drift makes +-1-step
    # shifts show up as ~1 cm of mismatch
    if controller_state is not None:
        home_steps = np.flatnonzero(controller_state == 0)
        t1 = int(home_steps[-1]) + 1 if len(home_steps) else 0
        jumps = [0] if t1 >= 4 else []
    else:
        tgt_jump = np.linalg.norm(np.diff(action[:, ACT_POS_SLICE], axis=0), axis=1)
        jumps = np.flatnonzero(tgt_jump > 0.02)
        t1 = int(jumps[0]) + 1 if len(jumps) else 0
    if len(jumps) == 0 or t1 < 4:  # never left HOME, or too few HOME steps
        skipped.append("home_echo")
    else:
        home = slice(1, t1 - 1)
        ee = state[:, 9:12]
        err0 = np.linalg.norm(action[home, ACT_POS_SLICE] - ee[home], axis=1).mean()
        errp = np.linalg.norm(
            action[home, ACT_POS_SLICE] - ee[1 + home.start : home.stop + 1], axis=1
        ).mean()
        errm = np.linalg.norm(
            action[home, ACT_POS_SLICE] - ee[home.start - 1 : home.stop - 1], axis=1
        ).mean()
        if err0 >= 1e-3:
            flags.append(
                flag(
                    "alignment_home_echo",
                    f"action does not echo same-step EE pose in HOME ({err0:.2e})",
                )
            )
        elif err0 * 5 >= min(errp, errm):
            flags.append(
                flag(
                    "alignment_home_echo",
                    f"same-step match not clearly better than +-1 step "
                    f"({err0:.2e} vs {errp:.2e}/{errm:.2e})",
                )
            )
    return flags, skipped


def check_frames(
    rgb: np.ndarray, cam: str, recorded_stale, cfg: AuditCfg, observed: dict
) -> list[dict]:
    flags = []
    luma = rgb.reshape(len(rgb), -1).mean(axis=1)
    black_frac = float((luma < cfg.black_luma_max).mean())
    observed["min_mean_luma"] = min(observed.get("min_mean_luma", 255.0), float(luma.mean()))
    if black_frac > cfg.black_frac_reject:
        flags.append(
            flag("video_black", f"{cam}: {black_frac:.0%} frames below luma {cfg.black_luma_max}")
        )
    # raw sim frames repeat bit-exactly when stale — same test the recorder uses
    ident = np.array([np.array_equal(rgb[t], rgb[t - 1]) for t in range(1, len(rgb))])
    frozen_frac = float(ident.mean()) if len(ident) else 0.0
    observed["max_frozen_frac"] = max(observed.get("max_frozen_frac", 0.0), frozen_frac)
    if frozen_frac > cfg.frozen_frac_reject:
        flags.append(flag("video_frozen", f"{cam}: {frozen_frac:.0%} identical consecutive frames"))
    elif frozen_frac > cfg.frozen_frac_warn:
        flags.append(
            flag("video_static_warn", f"{cam}: {frozen_frac:.0%} identical consecutive frames")
        )
    if recorded_stale is not None and recorded_stale > cfg.stale_frac_reject:
        flags.append(flag("stale_frames", f"{cam}: recorder stale_frame_frac={recorded_stale:.2f}"))
    return flags


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--src", type=str, required=True, help="recorder output dir")
    parser.add_argument("--episodes", type=int, default=None, help="only first N episodes (dev)")
    parser.add_argument(
        "--dry_run", action="store_true", help="print only, don't write audit files"
    )
    parser.add_argument("--strict", action="store_true", help="exit 1 if any episode is rejected")
    args = parser.parse_args()
    cfg = AuditCfg()

    src = Path(args.src)
    meta = json.loads((src / "meta.json").read_text())
    cams = meta.get("cameras", [])
    # each task family has its own outcome taxonomy for the label cross-check
    grasp_task = "pick" in meta.get("task", "")
    righting_task = "right" in meta.get("task", "")
    eps_meta = [
        json.loads(line)
        for line in (src / "episodes.jsonl").read_text().splitlines()
        if line.strip()
    ]
    if args.episodes is not None:
        eps_meta = eps_meta[: args.episodes]

    checks_run = ["I1_tensors", "I2_teleport", "I3_frames", "I4_alignment"]
    checks_skipped: list[dict] = []
    observed: dict = {}
    episodes: list[dict] = []
    n_outcome_checked = 0
    witness_skips = {"gripper": 0, "home_echo": 0}

    for em in eps_meta:
        ep = int(em["episode_index"])
        data = np.load(src / em["file"])
        state = data["state"].astype(np.float64)
        action = data["action"].astype(np.float64)
        success = em.get("success")

        flags = check_tensors(state, action, cfg)
        clean = not flags
        if len(state) != em["length"]:
            flags.append(
                flag("length_mismatch", f"{len(state)} frames vs jsonl length {em['length']}")
            )
        if clean:
            flags += check_teleport(state, cfg, observed)
            cs = data["controller_state"] if "controller_state" in data else None
            al_flags, al_skipped = check_alignment(state, action, cfg, controller_state=cs)
            flags += al_flags
            for w in al_skipped:
                witness_skips[w] += 1

        stale = em.get("stale_frame_frac") or {}
        for cam in cams:
            key = f"rgb_{cam}"
            if key not in data:
                flags.append(flag("video_missing", f"{cam}: no {key} array in npz"))
                continue
            flags += check_frames(data[key], cam, stale.get(cam), cfg, observed)

        # privileged label cross-check — only when cup-pose extras are recorded
        # AND the task matches the classifier's taxonomy
        outcome = None
        has_pose = "cup_pos" in data and "cup_quat" in data
        if clean and grasp_task and has_pose:
            n_outcome_checked += 1
            outcome, ev = classify_episode(
                state,
                action,
                data["cup_pos"].astype(np.float64),
                data["cup_quat"].astype(np.float64),
                success_latch=bool(success),
            )
            if success is True and outcome != "success":
                flags.append(
                    flag("label_mismatch", f"labeled success but outcome={outcome} ({ev})")
                )
            elif success is False and ev["held_at_end"]:
                flags.append(flag("label_mismatch", "labeled failure but cup held at end"))
        elif clean and righting_task and has_pose and "controller_state" in data:
            n_outcome_checked += 1
            outcome, ev = classify_righting_episode(
                state,
                action,
                data["cup_pos"].astype(np.float64),
                data["cup_quat"].astype(np.float64),
                data["controller_state"],
                success_latch=bool(success),
            )
            if success is True and outcome != "righted":
                flags.append(
                    flag("label_mismatch", f"labeled success but outcome={outcome} ({ev})")
                )
            elif success is False and outcome == "righted" and ev["end_tilt_deg"] < 10.0:
                flags.append(flag("label_mismatch", "labeled failure but cup ends righted"))
        elif clean and grasp_task and success is not None:
            flags += check_labels(state, action, success, cfg)  # also grasp-taxonomy-specific

        rec = episode_record(ep, flags)
        rec["success"] = success
        if outcome is not None:
            rec["outcome"] = outcome  # converter's --label_policy relabel/reject reads this
        episodes.append(rec)

    if n_outcome_checked:
        checks_run.append("I5_outcome_labels")
    elif not (grasp_task or righting_task):
        checks_skipped.append(
            {
                "check": "I5_outcome_labels",
                "reason": f"task {meta.get('task')!r} has no outcome taxonomy",
            }
        )
    else:
        checks_skipped.append(
            {"check": "I5_outcome_labels", "reason": "no cup-pose/controller-state extras in npz"}
        )
    observed["outcome_checked"] = n_outcome_checked
    observed["witness_skips"] = witness_skips

    report = make_report(
        str(src), "intermediates", cfg, episodes, checks_run, checks_skipped, observed=observed
    )
    s = report["summary"]
    print(
        f"\n=== intermediates audit {src.name}: {s['episodes']} episodes | "
        f"ok {s['ok']} / warn {s['warn']} / reject {s['rejected']} "
        f"(rejection rate {s['rejection_rate']:.1%}) ==="
    )
    for sk in checks_skipped:
        print(f"  skipped {sk['check']}: {sk['reason']}")
    print(f"observed: {json.dumps(observed)}")
    for e in episodes:
        for f in e["flags"]:
            print(
                f"  ep{e['episode_index']:05d} {f['severity'].upper():6s} {f['flag']}: {f['detail']}"
            )

    if not args.dry_run:
        with (src / "audit.jsonl").open("w") as fh:
            for e in episodes:
                fh.write(json.dumps(e) + "\n")
        write_report(src / "audit_summary.json", report)
        print(f"AUDIT_OK -> {src / 'audit.jsonl'} + audit_summary.json")
    else:
        print("AUDIT_OK (dry run, nothing written)")
    if args.strict and s["rejected"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
