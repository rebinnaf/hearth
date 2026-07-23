#!/usr/bin/env bash
# hearth/setup/restore.sh — fast path when the persistent volume already carries
# a hearth install (conda envs + IsaacLab under $HEARTH_ROOT).
#
# This is the generalized, provider-agnostic version of the old Lambda "restore
# the session" recipe: a fresh MACHINE attaches the persistent VOLUME, and all
# that's actually missing is the machine-local userspace (graphics libs, driver
# match) plus the render caches. ~5 minutes vs. a full bootstrap.
#
# Use bootstrap.sh instead if $HEARTH_ROOT is empty (nothing installed yet).
#
# Usage:
#   HEARTH_ROOT=/mnt/persistent/hearth ./setup/restore.sh
#   ./setup/restore.sh --no-driver     # never touch the kernel driver / reboot
set -euo pipefail
cd "$(dirname "$0")"
# shellcheck source=setup/common.sh
source ./common.sh

TOUCH_DRIVER=1
for arg in "$@"; do
  case "$arg" in
    --no-driver) TOUCH_DRIVER=0 ;;
    -h|--help) grep -E '^#( |$)' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) hearth::err "unknown flag: $arg"; exit 2 ;;
  esac
done

if [ ! -x "$HEARTH_CONDA_DIR/bin/conda" ]; then
  hearth::err "no conda under $HEARTH_ROOT — this volume has no install."
  hearth::err "Run ./setup/bootstrap.sh instead."
  exit 1
fi
hearth::log "restoring machine-local state for $HEARTH_ROOT"

# --- graphics libraries + driver match ---------------------------------------
if hearth::has_apt; then
  sudo apt-get update
  # shellcheck disable=SC2046
  sudo apt-get install -y $(hearth::base_pkgs) $(hearth::graphics_pkgs)
  VER="$(hearth::driver_major || true)"
  if [ -n "$VER" ]; then
    hearth::log "detected NVIDIA driver major: $VER"
    # shellcheck disable=SC2046
    sudo apt-get install -y $(hearth::nvidia_pkgs "$VER")
    if [ "$TOUCH_DRIVER" -eq 1 ] && ! hearth::verify_gpu; then
      hearth::warn "GPU not usable — installing full driver + rebooting; re-run after reboot"
      sudo apt-get install -y "nvidia-driver-${VER}-server"
      sudo reboot
    fi
  else
    hearth::warn "no NVIDIA driver detected — install one for your GPU, then re-run"
  fi
  sudo loginctl enable-linger "$(whoami)" 2>/dev/null || true
else
  hearth::warn "no apt-get — install graphics libs manually (see doctor.sh output)"
fi

# --- render caches ------------------------------------------------------------
# Cold caches only cost a slow first launch (extensions/shaders recompile), so a
# missing state dir is a warning, not a failure.
restore_cache() {  # $1 = subdir under instance-state, $2 = dest
  if [ -d "$HEARTH_STATE_DIR/$1" ]; then
    mkdir -p "$2"
    rsync -a "$HEARTH_STATE_DIR/$1/" "$2/"
    hearth::ok "restored $2"
  else
    hearth::warn "no cached $1 in $HEARTH_STATE_DIR — first launch will be slow"
  fi
}
restore_cache cache-ov     "$HOME/.cache/ov"
restore_cache cache-nvidia "$HOME/.cache/nvidia"
restore_cache dot-nv       "$HOME/.nv"

hearth::verify_gpu || hearth::warn "GPU path not confirmed — see above"
hearth::log "running doctor"
./doctor.sh || true
cat <<EOF

${_c_green}restore complete.${_c_off}
  activate sim:     source "$(hearth::conda_sh)" && conda activate hearth
  activate convert: source "$(hearth::conda_sh)" && conda activate lerobot
EOF
