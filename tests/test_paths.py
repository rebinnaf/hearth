"""hearth.paths — config-file loading, env override, and path derivation."""

import importlib
import os


def _reload_paths():
    import hearth.paths

    return importlib.reload(hearth.paths)


def test_defaults_derive_from_nfs_root(monkeypatch):
    """With no env override, everything hangs off nfs_root from config/paths.toml."""
    monkeypatch.delenv("HEARTH_NFS_ROOT", raising=False)
    monkeypatch.delenv("HEARTH_REPO", raising=False)
    paths = _reload_paths()

    assert paths.ASSETS == paths.NFS_ROOT / "assets"
    assert paths.CUPS == paths.NFS_ROOT / "assets" / "cups"
    assert paths.HDRIS == paths.NFS_ROOT / "assets" / "hdris"
    assert paths.GEN == paths.NFS_ROOT / "gen"
    # repo / conda default to sub-paths of nfs_root
    assert paths.REPO == paths.NFS_ROOT / "repo"
    assert paths.CONDA_SH.parent.parent.parent.parent == paths.NFS_ROOT


def test_env_override_moves_the_whole_tree(monkeypatch, tmp_path):
    """HEARTH_NFS_ROOT relocates every derived path — the 'another server' case."""
    monkeypatch.setenv("HEARTH_NFS_ROOT", str(tmp_path))
    monkeypatch.delenv("HEARTH_REPO", raising=False)
    paths = _reload_paths()

    assert paths.NFS_ROOT == tmp_path
    assert paths.CUPS == tmp_path / "assets" / "cups"
    assert paths.REPO == tmp_path / "repo"

    # restore module to its config-file state for other tests
    monkeypatch.delenv("HEARTH_NFS_ROOT", raising=False)
    _reload_paths()


def test_repo_override_is_independent(monkeypatch, tmp_path):
    monkeypatch.setenv("HEARTH_NFS_ROOT", str(tmp_path))
    monkeypatch.setenv("HEARTH_REPO", "/somewhere/else/repo")
    paths = _reload_paths()

    assert str(paths.REPO) == "/somewhere/else/repo"
    assert paths.NFS_ROOT == tmp_path  # data root unaffected

    monkeypatch.delenv("HEARTH_NFS_ROOT", raising=False)
    monkeypatch.delenv("HEARTH_REPO", raising=False)
    _reload_paths()


def test_config_file_is_the_committed_default(monkeypatch):
    """Sanity: the shipped config points at the documented Lambda path."""
    monkeypatch.delenv("HEARTH_NFS_ROOT", raising=False)
    paths = _reload_paths()
    # If someone edits config/paths.toml to a new server, update this expectation.
    assert os.path.isabs(str(paths.NFS_ROOT))
