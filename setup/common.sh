# shellcheck shell=bash
# hearth/setup/common.sh — shared config + helpers for the setup scripts.
#
# SOURCE this file; do not execute it. It defines version pins, the persistent
# install layout, and helper functions used by bootstrap.sh / restore.sh /
# doctor.sh. It is provider-agnostic: nothing here hardcodes Lambda.
#
#   source "$(dirname "$0")/common.sh"
#
# Everything is overridable from the environment so a teammate on any box /
# any GPU / any cloud can point it at their own persistent volume:
#
#   HEARTH_ROOT   persistent install prefix (conda + IsaacLab + caches live here;
#                 must survive machine termination). Default: /lambda/nfs/hearth
#                 on Lambda, else $HOME/hearth-env.
#   HEARTH_REPO   path to this git checkout (auto-detected from the script dir).

# ---- version pins (keep in sync with markdowns/reference/environment.md) ------
HEARTH_PY_VERSION="${HEARTH_PY_VERSION:-3.11}"
HEARTH_TORCH="${HEARTH_TORCH:-2.7.0}"
HEARTH_TORCHVISION="${HEARTH_TORCHVISION:-0.22.0}"
HEARTH_TORCH_INDEX="${HEARTH_TORCH_INDEX:-https://download.pytorch.org/whl/cu128}"
HEARTH_ISAACSIM="${HEARTH_ISAACSIM:-5.1.0}"
HEARTH_ISAACLAB_REF="${HEARTH_ISAACLAB_REF:-v2.3.2}"
HEARTH_LEROBOT="${HEARTH_LEROBOT:-0.4.4}"

# ---- persistent layout -------------------------------------------------------
# Default the root to Lambda's NFS if it exists, otherwise a home-dir volume the
# teammate is expected to point at a real persistent disk.
if [ -z "${HEARTH_ROOT:-}" ]; then
  if [ -d /lambda/nfs/hearth ]; then
    HEARTH_ROOT=/lambda/nfs/hearth
  else
    HEARTH_ROOT="$HOME/hearth-env"
  fi
fi
export HEARTH_ROOT
HEARTH_CONDA_DIR="${HEARTH_CONDA_DIR:-$HEARTH_ROOT/miniconda3}"
HEARTH_ISAACLAB_DIR="${HEARTH_ISAACLAB_DIR:-$HEARTH_ROOT/IsaacLab}"
HEARTH_PIP_CACHE="${HEARTH_PIP_CACHE:-$HEARTH_ROOT/.pip-cache}"
HEARTH_STATE_DIR="${HEARTH_STATE_DIR:-$HEARTH_ROOT/instance-state}"

# Auto-detect the repo checkout from this file's location (setup/ is at repo root).
if [ -z "${HEARTH_REPO:-}" ]; then
  _common_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  HEARTH_REPO="$(cd "$_common_dir/.." && pwd)"
fi
export HEARTH_REPO

# ---- logging -----------------------------------------------------------------
_c_blue=$'\033[36m'; _c_green=$'\033[32m'; _c_yellow=$'\033[33m'; _c_red=$'\033[31m'; _c_off=$'\033[0m'
hearth::log()  { printf '%s[hearth]%s %s\n'  "$_c_blue"   "$_c_off" "$*"; }
hearth::ok()   { printf '%s  ok%s %s\n'      "$_c_green"  "$_c_off" "$*"; }
hearth::warn() { printf '%swarn%s %s\n'      "$_c_yellow" "$_c_off" "$*" >&2; }
hearth::err()  { printf '%s FAIL%s %s\n'     "$_c_red"    "$_c_off" "$*" >&2; }

hearth::need_cmd() { command -v "$1" >/dev/null 2>&1; }

# ---- OS / package manager ----------------------------------------------------
# Only Debian/Ubuntu (apt) is auto-supported — that's what every hearth image has
# been. On anything else we print the package list and let the operator install
# the equivalents rather than pretending to support every distro.
hearth::has_apt() { hearth::need_cmd apt-get; }

# System libraries required on a barebones image for the RTX renderer + MDL
# materials + NVENC livestream. Everything here is load-bearing: the mesa/X11
# libs are what stop libneuray.so from dying with exit 137, per environment.md.
hearth::base_pkgs() { echo "tmux ffmpeg git build-essential cmake rsync"; }
hearth::graphics_pkgs() {
  echo "libglu1-mesa libegl1 libxt6 libxi6 libxrandr2 libxinerama1 libxcursor1 \
        libsm6 libice6 libatomic1 libgomp1 libfreetype6 libfontconfig1 vulkan-tools"
}

# ---- NVIDIA driver detection -------------------------------------------------
# Return the driver MAJOR version (e.g. 580) from the loaded kernel module, or
# nvidia-smi, or empty if no driver is present. NEVER hardcode this — recent
# images have shipped 570 where the docs assumed 580, and the mismatch silently
# falls back to llvmpipe (= no GPU). See environment.md 2026-07-22.
hearth::driver_major() {
  if [ -r /proc/driver/nvidia/version ]; then
    grep -oE '[0-9]+\.[0-9]+\.[0-9]+' /proc/driver/nvidia/version | head -1 | cut -d. -f1
  elif hearth::need_cmd nvidia-smi; then
    nvidia-smi --query-gpu=driver_version --format=csv,noheader 2>/dev/null | head -1 | cut -d. -f1
  fi
}

# Version-matched NVIDIA userspace libs (GL + NVENC/NVDEC + FBC). Must match the
# loaded kernel module's major, hence the detected $1.
hearth::nvidia_pkgs() {
  local v="$1"
  echo "nvidia-utils-${v}-server libnvidia-gl-${v}-server libnvidia-encode-${v}-server \
        libnvidia-decode-${v}-server libnvidia-fbc1-${v}-server"
}

# ---- GPU verification --------------------------------------------------------
# Returns 0 only if a real NVIDIA GPU is visible to both CUDA and Vulkan. The
# llvmpipe check is the important one: a driver/userspace mismatch makes Vulkan
# fall back to software and Isaac reports "no suitable CUDA GPU" despite libs.
hearth::verify_gpu() {
  local ok=0
  if hearth::need_cmd nvidia-smi && nvidia-smi >/dev/null 2>&1; then
    hearth::ok "nvidia-smi: $(nvidia-smi --query-gpu=name,driver_version --format=csv,noheader | head -1)"
  else
    hearth::err "nvidia-smi not working — no usable NVIDIA driver"; ok=1
  fi
  if hearth::need_cmd vulkaninfo; then
    local dev
    dev="$(vulkaninfo --summary 2>/dev/null | grep -m1 deviceName || true)"
    if echo "$dev" | grep -qi llvmpipe; then
      hearth::err "Vulkan fell back to llvmpipe (software) — driver/userspace mismatch, GPU NOT usable"; ok=1
    elif [ -n "$dev" ]; then
      hearth::ok "Vulkan: ${dev#*= }"
    else
      hearth::warn "vulkaninfo returned no device — check the driver libs"
    fi
  else
    hearth::warn "vulkaninfo not installed (part of vulkan-tools) — cannot confirm the GPU path"
  fi
  return $ok
}

# ---- conda -------------------------------------------------------------------
hearth::conda_sh() { echo "$HEARTH_CONDA_DIR/etc/profile.d/conda.sh"; }
hearth::conda_env_exists() {
  [ -x "$HEARTH_CONDA_DIR/bin/conda" ] && \
    "$HEARTH_CONDA_DIR/bin/conda" env list 2>/dev/null | awk '{print $1}' | grep -qx "$1"
}
