"""Cup registry: one dir per cup (cup.usd + params.json) + registry.json index.

The index is what everything else consumes: the env cfg samples
`passing_usd_paths()` into a MultiUsdFileCfg, the dataset card charts
`coverage_stats()`, and the instance's gauntlet_sim fills the `sim` slot.

Kept lerobot/torch-free AND importable inside the sim env (json + pathlib +
numpy only) — the env cfg imports passing_usd_paths at build time.
"""

import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

REGISTRY_VERSION = 1


def _jsonable(o):
    """numpy scalars/arrays leak out of trimesh comparisons — coerce at the sink."""
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    raise TypeError(f"not JSON serializable: {type(o)}")


def write_registry(out_dir: Path, entries: list[dict], meta: dict) -> dict:
    passing = [e for e in entries if e["gauntlet"]["static"]["verdict"] == "pass"]
    reg = {
        "schema_version": REGISTRY_VERSION,
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        **meta,
        "count_pass": len(passing),
        "count_reject": len(entries) - len(passing),
        "cups": entries,
    }
    (Path(out_dir) / "registry.json").write_text(json.dumps(reg, indent=1, default=_jsonable))
    return reg


def load_registry(cups_dir: Path) -> dict | None:
    f = Path(cups_dir) / "registry.json"
    return json.loads(f.read_text()) if f.exists() else None


def passing_usd_paths(cups_dir: Path, require_sim: bool = False) -> list[str]:
    """Absolute USD paths of gauntlet-passing cups — MultiUsdFileCfg input."""
    reg = load_registry(cups_dir)
    if reg is None:
        return []
    out = []
    for cup in reg["cups"]:
        g = cup["gauntlet"]
        if g["static"]["verdict"] != "pass":
            continue
        if require_sim and not (g.get("sim") and g["sim"].get("verdict") == "pass"):
            continue
        out.append(str(Path(cups_dir) / cup["usd"]))
    return out


def cup_params_by_usd(cups_dir: Path) -> dict[str, dict]:
    """usd-path -> {cup_id + params} for episode-metadata lookup at runtime."""
    reg = load_registry(cups_dir)
    if reg is None:
        return {}
    return {
        str(Path(cups_dir) / cup["usd"]): {"cup_id": cup["id"], **cup["params"]}
        for cup in reg["cups"]
        if cup["usd"] is not None  # rejects carry params.json but no USD
    }


def coverage_stats(cups_dir: Path) -> dict:
    reg = load_registry(cups_dir)
    if reg is None:
        return {}
    passing = [c for c in reg["cups"] if c["gauntlet"]["static"]["verdict"] == "pass"]
    if not passing:
        return {"count_pass": 0}
    frac = lambda f: round(sum(1 for c in passing if f(c)) / len(passing), 3)
    reject_reasons: dict[str, int] = {}
    for c in reg["cups"]:
        for k in c["gauntlet"]["static"].get("failed", []):
            reject_reasons[k] = reject_reasons.get(k, 0) + 1
    heights = sorted(c["params"]["height_m"] for c in passing)
    masses = sorted(c["derived"]["mass_kg"] for c in passing)
    return {
        "count_pass": len(passing),
        "count_reject": reg["count_reject"],
        "handle_frac": frac(lambda c: c["params"]["has_handle"]),
        "profiles": {
            p: frac(lambda c, p=p: c["params"]["profile"] == p)
            for p in ("straight", "convex", "concave")
        },
        "height_m_range": [heights[0], heights[-1]],
        "mass_kg_range": [masses[0], masses[-1]],
        "grasp_site_fits": {
            s: frac(lambda c, s=s: c["grasp_sites"].get(s, {}).get("fits", False))
            for s in ("rim", "body", "handle")
        },
        "reject_reasons": reject_reasons,
    }
