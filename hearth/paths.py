"""Deployment paths — the single source of truth for where hearth's data, code,
and conda install live on the machine that runs simulation.

Values load once from ``config/paths.toml``; the ``HEARTH_NFS_ROOT`` /
``HEARTH_REPO`` env vars override the file for one-off runs (e.g. pointing local
Mac scripts at the ``.nfs-mirror/`` mirror without editing the committed file).
Every path the pipeline uses is *derived* from ``nfs_root`` — to move the whole
deployment to another server, change one value. See the README "Configuration"
section.
"""

from __future__ import annotations

import os
import tomllib
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
_CONFIG_FILE = _REPO_ROOT / "config" / "paths.toml"


def _load_config() -> dict:
    if _CONFIG_FILE.exists():
        return tomllib.loads(_CONFIG_FILE.read_text())
    return {}


_cfg = _load_config()

# --- roots (env var wins, then config file, then a built-in default) ----------
NFS_ROOT: Path = Path(
    os.environ.get("HEARTH_NFS_ROOT") or _cfg.get("nfs_root", "/lambda/nfs/hearth")
)
REPO: Path = Path(os.environ.get("HEARTH_REPO") or _cfg.get("repo") or NFS_ROOT / "repo")
CONDA_SH: Path = Path(
    _cfg.get("conda_sh") or NFS_ROOT / "miniconda3" / "etc" / "profile.d" / "conda.sh"
)

# --- derived asset / data paths ----------------------------------------------
ASSETS: Path = NFS_ROOT / "assets"
CUPS: Path = ASSETS / "cups"
HDRIS: Path = ASSETS / "hdris"
PBR: Path = ASSETS / "pbr"
PROPS: Path = ASSETS / "props"
TEXTURES: Path = ASSETS / "textures"
GEN: Path = NFS_ROOT / "gen"
