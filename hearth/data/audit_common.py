"""Shared audit vocabulary: thresholds, flag severities, report schema.

Both audit stages (intermediates sim-side, shipped dataset Mac-side) and the
converter's rejection hook import this, so verdicts mean the same thing
everywhere. stdlib + numpy only — importable in every env (sim conda,
lerobot conda, Mac venv).

Verdict model: a check that fails attaches a named flag to the episode; each
flag name has a fixed severity; the episode verdict is the worst severity
among its flags. `reject` episodes are dropped at conversion (and counted in
the rejection rate on the dataset card); `warn` ships but is visible in the
report and viewer.
"""

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

OK, WARN, REJECT = "ok", "warn", "reject"
_ORDER = {OK: 0, WARN: 1, REJECT: 2}

AUDIT_VERSION = 1

# outcome taxonomy (plan1a doc) — enum shared by outcome.py and the checks
OUTCOMES = (
    "success",
    "success_then_drop",
    "drop_during_lift",
    "miss",
    "knock_over",
    "stall_timeout",
    "unknown",
)

FAILURE_MODES = ("none", "offset_grasp", "early_release", "shallow_descend")


@dataclass
class AuditCfg:
    """All audit thresholds. Values assume 50 fps episodes.

    Teleport thresholds carry ~3x headroom over the maxima observed on the
    shipped demo-v2 / 100ep sets (recorded in plan1a-requirements-and-steps.md)
    so they trip on discontinuities, not on fast-but-real motion.
    """

    # C2 teleport: max plausible per-step deltas
    max_joint_step_rad: float = 0.2
    max_ee_step_m: float = 0.10
    # C1 tensor sanity
    quat_norm_tol: float = 0.02
    gripper_cmd_tol: float = 1e-3  # |abs(gripper cmd) - 1| above this = out of {-1,+1}
    # C3 stats envelope (precomputed per-episode stats vs actual data)
    stats_tol: float = 1e-3
    # C4 video
    black_luma_max: float = 8.0  # mean 8-bit luma below this = black frame
    frozen_mad_max: float = 0.5  # mean |delta| between consecutive frames below this = identical
    black_frac_reject: float = 0.5  # fraction of frames black
    frozen_frac_warn: float = 0.7  # HOLD keeps the scene static — some identity is legitimate
    frozen_frac_reject: float = 0.9  # near-total identity = frozen camera
    frame_count_tol: int = 3  # decoded-vs-expected frame count slack (seek boundaries)
    # C5 label heuristics / holding band (mirrors SuccessCfg)
    min_finger_gap: float = 0.008  # below = pinched air
    # "open at end" is judged against the episode's own initial (open) gap:
    # wide-cup holds sit only ~3 mm below full open (0.0775 vs 0.080 seen on
    # the 100ep set), so a fixed absolute threshold can't separate them
    open_gap_margin: float = 0.002  # within this of initial open gap = not holding
    # intermediates-stage extras
    stale_frac_reject: float = 0.9  # recorder's stale_frame_frac (it already warns > 0.8)


# flag name -> severity; unknown flags default to WARN so a new check can
# never silently reject
FLAG_SEVERITY = {
    # C1
    "nan_state": REJECT,
    "nan_action": REJECT,
    "state_dim": REJECT,
    "action_dim": REJECT,
    "quat_norm": WARN,
    "gripper_range": WARN,
    # C2
    "teleport_joint": REJECT,
    "teleport_ee": REJECT,
    # C3
    "frame_index_gap": REJECT,
    "length_mismatch": REJECT,
    "index_range": REJECT,
    "stats_envelope": WARN,
    # C4
    "video_missing": REJECT,
    "video_short": REJECT,
    "video_black": REJECT,
    "video_frozen": REJECT,
    "video_static_warn": WARN,
    # C5
    "label_open_at_end": WARN,
    "label_release_before_end": WARN,
    "label_mismatch": WARN,  # stage-1 outcome-vs-latch cross-check
    # C6 / sidecar
    "params_row_missing": WARN,
    "failure_mode_unknown": WARN,
    "outcome_unknown": WARN,
    # intermediates
    "stale_frames": REJECT,
    "alignment_gripper": REJECT,
    "alignment_home_echo": REJECT,
}


def flag_severity(name: str) -> str:
    return FLAG_SEVERITY.get(name, WARN)


def verdict_of(flags: list[dict]) -> str:
    v = OK
    for f in flags:
        s = flag_severity(f["flag"])
        if _ORDER[s] > _ORDER[v]:
            v = s
    return v


def flag(name: str, detail: str = "") -> dict:
    return {"flag": name, "severity": flag_severity(name), "detail": detail}


# --- shared per-episode array checks (state (T,16) f, action (T,8) f) ---
# used by both audit stages; numpy only

STATE_DIM, ACTION_DIM = 16, 8
FINGERS = slice(7, 9)
STATE_QUAT = slice(12, 16)
ACT_QUAT = slice(3, 7)
EE_POS = slice(9, 12)
JOINTS = slice(0, 7)
ACT_POS_SLICE = slice(0, 3)
ACT_GRIP = 7


def check_tensors(state: np.ndarray, action: np.ndarray, cfg: "AuditCfg") -> list[dict]:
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


def check_teleport(state: np.ndarray, cfg: "AuditCfg", observed: dict) -> list[dict]:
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


def check_labels(state: np.ndarray, action: np.ndarray, success, cfg: "AuditCfg") -> list[dict]:
    if success is not True:  # heuristics only sanity-check positive labels
        return []
    flags = []
    gap = state[:, FINGERS].sum(axis=1)
    closed_cmd = action[:, ACT_GRIP] < 0
    open_ref = float(gap[:5].mean())  # episode starts in HOME with gripper open
    held_at_end = (
        bool(closed_cmd[-1]) and cfg.min_finger_gap < gap[-1] < open_ref - cfg.open_gap_margin
    )
    if not held_at_end:
        flags.append(
            flag(
                "label_open_at_end",
                f"success episode ends gap={gap[-1]:.4f} (open ref {open_ref:.4f}), "
                f"closed_cmd={bool(closed_cmd[-1])}",
            )
        )
    if np.any(closed_cmd[:-1] & ~closed_cmd[1:]):
        t = int(np.flatnonzero(closed_cmd[:-1] & ~closed_cmd[1:])[0]) + 1
        flags.append(flag("label_release_before_end", f"gripper reopened at t={t}"))
    return flags


def episode_record(episode_index: int, flags: list[dict]) -> dict:
    return {"episode_index": int(episode_index), "verdict": verdict_of(flags), "flags": flags}


def make_report(
    source: str,
    stage: str,
    cfg: AuditCfg,
    episodes: list[dict],
    checks_run: list[str],
    checks_skipped: list[dict] | None = None,
    dataset_flags: list[dict] | None = None,
    observed: dict | None = None,
) -> dict:
    """Assemble the report written as audit_report.json / audit_summary.json."""
    n = len(episodes)
    counts = {OK: 0, WARN: 0, REJECT: 0}
    for e in episodes:
        counts[e["verdict"]] += 1
    label_flags = sum(
        1 for e in episodes if any(f["flag"].startswith("label_") for f in e["flags"])
    )
    return {
        "audit_version": AUDIT_VERSION,
        "stage": stage,  # "intermediates" | "dataset"
        "source": source,
        "generated": datetime.now(UTC).isoformat(timespec="seconds"),
        "cfg": asdict(cfg),
        "checks_run": checks_run,
        "checks_skipped": checks_skipped or [],
        "summary": {
            "episodes": n,
            "ok": counts[OK],
            "warn": counts[WARN],
            "rejected": counts[REJECT],
            "rejection_rate": round(counts[REJECT] / n, 4) if n else 0.0,
            "label_flags": label_flags,
            "dataset_flags": dataset_flags or [],
            "observed": observed or {},
        },
        "episodes": episodes,
    }


def write_report(path: Path, report: dict) -> None:
    path.write_text(json.dumps(report, indent=1))


def load_report(path: Path) -> dict:
    return json.loads(path.read_text())


def merge_conversion_reports(reports: list[dict], source: str) -> dict:
    """Merge per-shard conversion reports (make_report stage='conversion')
    into one, renumbering episode_index sequentially in shard order — the
    same order lerobot's aggregate_datasets assigns. Used by convert_parallel
    and aggregate_batches; lerobot-free so it's testable on the Mac.
    """
    episodes: list[dict] = []
    relabeled: list = []
    skipped: dict[str, list] = {}
    src_total = 0
    checks_run: list[str] = []
    checks_skipped: list[dict] = []
    for rep in reports:
        for e in rep["episodes"]:
            e = dict(e)
            e["episode_index"] = len(episodes)
            episodes.append(e)
        s = rep["summary"]
        src_total += s.get("source_episodes", s["episodes"])
        for k, v in s.get("skipped", {}).items():
            skipped.setdefault(k, []).extend(v)
        relabeled += s.get("relabeled", [])
        for c in rep.get("checks_run", []):
            if c not in checks_run:
                checks_run.append(c)
        for c in rep.get("checks_skipped", []):
            if c not in checks_skipped:
                checks_skipped.append(c)
    merged = make_report(source, "conversion", AuditCfg(), episodes, checks_run, checks_skipped)
    merged["cfg"] = reports[0]["cfg"]  # shards share one cfg; keep it verbatim
    n_skipped = sum(len(v) for v in skipped.values())
    merged["summary"].update(
        {
            "source_episodes": src_total,
            "skipped": skipped,
            "relabeled": relabeled,
            "rejection_rate": round(n_skipped / src_total, 4) if src_total else 0.0,
        }
    )
    return merged


def load_verdicts(record_dir: Path) -> dict[int, dict]:
    """Stage-1 verdicts for the converter: episode_index -> episode record.

    Reads <record_dir>/audit.jsonl (one episode record per line). Returns {}
    if no audit has been run (converter's --audit auto proceeds, require aborts).
    """
    f = Path(record_dir) / "audit.jsonl"
    if not f.exists():
        return {}
    out = {}
    for line in f.read_text().splitlines():
        if line.strip():
            rec = json.loads(line)
            out[int(rec["episode_index"])] = rec
    return out
