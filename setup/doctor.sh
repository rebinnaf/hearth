#!/usr/bin/env bash
# hearth/setup/doctor.sh — verify a box can actually run hearth. Read-only.
#
# Prints a green/red checklist and exits non-zero if anything critical is broken.
# Run it any time: after bootstrap/restore, or when a launch fails mysteriously.
#
#   ./setup/doctor.sh
set -uo pipefail
cd "$(dirname "$0")"
# shellcheck source=setup/common.sh
source ./common.sh

fails=0
hearth::log "checking $HEARTH_ROOT (repo: $HEARTH_REPO)"

# GPU + graphics path (the usual culprit).
hearth::verify_gpu || fails=$((fails+1))

# The neuray/MDL library must resolve all its shared objects, or the RTX
# renderer dies with exit 137 the moment materials load (environment.md).
neuray="$(ls "$HEARTH_CONDA_DIR"/envs/hearth/lib/python*/site-packages/isaacsim/extscache/omni.iray.libs-*/bin/iray/libneuray.so 2>/dev/null | head -1 || true)"
if [ -n "$neuray" ]; then
  missing="$(ldd "$neuray" 2>/dev/null | grep 'not found' || true)"
  if [ -z "$missing" ]; then hearth::ok "libneuray.so resolves all libs"
  else hearth::err "libneuray.so missing libs:"; echo "$missing"; fails=$((fails+1)); fi
else
  hearth::warn "libneuray.so not found (isaacsim not installed yet?)"
fi

# Conda envs.
if [ -x "$HEARTH_CONDA_DIR/bin/conda" ]; then
  hearth::ok "conda at $HEARTH_CONDA_DIR"
  # shellcheck source=/dev/null
  source "$(hearth::conda_sh)"
  if hearth::conda_env_exists hearth; then
    conda activate hearth
    if python -c "import isaaclab" 2>/dev/null; then
      hearth::ok "env hearth: isaaclab $(python -c 'import isaaclab; print(isaaclab.__version__)' 2>/dev/null)"
    else hearth::err "env hearth: 'import isaaclab' fails"; fails=$((fails+1)); fi
    if python -c "import hearth" 2>/dev/null; then hearth::ok "env hearth: hearth package importable"
    else hearth::err "env hearth: hearth package not installed (pip install -e \$HEARTH_REPO)"; fails=$((fails+1)); fi
    conda deactivate
  else hearth::err "conda env 'hearth' missing"; fails=$((fails+1)); fi
  if hearth::conda_env_exists lerobot; then hearth::ok "env lerobot present"
  else hearth::warn "conda env 'lerobot' missing (dataset conversion unavailable)"; fi
else
  hearth::err "no conda under $HEARTH_ROOT — run bootstrap.sh"; fails=$((fails+1))
fi

echo
if [ "$fails" -eq 0 ]; then hearth::ok "all critical checks passed"; exit 0
else hearth::err "$fails critical check(s) failed"; exit 1; fi
