#!/usr/bin/env bash
# hearth/setup/bootstrap.sh — full, provider-agnostic install from a bare GPU box.
#
# Takes a fresh Ubuntu machine with an NVIDIA GPU (Lambda, RunPod, a lab box,
# anywhere) to a working hearth sim + dataset toolchain. Idempotent: re-running
# skips whatever is already in place, so it doubles as a repair tool.
#
# What it builds (all under $HEARTH_ROOT so it survives machine termination):
#   1. system + graphics libraries (the RTX/MDL/NVENC userspace)
#   2. miniconda
#   3. the `hearth` env  — Isaac Sim 5.1 + Isaac Lab v2.3.2 (all sim/rendering)
#   4. the `lerobot` env — numpy 2 + lerobot 0.4.4 (dataset conversion)
#   5. `pip install -e` of this repo into the hearth env
#
# Usage:
#   HEARTH_ROOT=/mnt/persistent/hearth ./setup/bootstrap.sh          # full run
#   ./setup/bootstrap.sh --skip-system    # skip apt (libs already present)
#   ./setup/bootstrap.sh --sim-only       # skip the lerobot env
#   ./setup/bootstrap.sh --no-driver      # never touch the kernel driver / reboot
#
# See setup/README.md for the provider matrix and the persistent-volume model.
set -euo pipefail
cd "$(dirname "$0")"
# shellcheck source=setup/common.sh
source ./common.sh

SKIP_SYSTEM=0; SIM_ONLY=0; TOUCH_DRIVER=1
for arg in "$@"; do
  case "$arg" in
    --skip-system) SKIP_SYSTEM=1 ;;
    --sim-only)    SIM_ONLY=1 ;;
    --no-driver)   TOUCH_DRIVER=0 ;;
    -h|--help) grep -E '^#( |$)' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) hearth::err "unknown flag: $arg"; exit 2 ;;
  esac
done

hearth::log "HEARTH_ROOT = $HEARTH_ROOT"
hearth::log "HEARTH_REPO = $HEARTH_REPO"
mkdir -p "$HEARTH_ROOT" "$HEARTH_PIP_CACHE" "$HEARTH_STATE_DIR"
export PIP_CACHE_DIR="$HEARTH_PIP_CACHE"

# --- 1. system + graphics libraries ------------------------------------------
if [ "$SKIP_SYSTEM" -eq 0 ]; then
  if hearth::has_apt; then
    hearth::log "installing base + graphics libraries via apt"
    sudo apt-get update
    # shellcheck disable=SC2046
    sudo apt-get install -y $(hearth::base_pkgs) $(hearth::graphics_pkgs)

    VER="$(hearth::driver_major || true)"
    if [ -n "$VER" ]; then
      hearth::log "detected NVIDIA driver major: $VER — installing matched userspace libs"
      # shellcheck disable=SC2046
      sudo apt-get install -y $(hearth::nvidia_pkgs "$VER")
      # If apt's userspace minor drifts from the loaded kernel module they must
      # be reconciled with a full driver install + reboot (environment.md
      # 2026-07-22). Only do this when allowed, and re-exec after reboot.
      if [ "$TOUCH_DRIVER" -eq 1 ] && ! hearth::verify_gpu; then
        hearth::warn "GPU not usable after userspace libs — installing full driver + rebooting"
        hearth::warn "re-run this script after the reboot to continue"
        sudo apt-get install -y "nvidia-driver-${VER}-server"
        sudo reboot
      fi
    else
      hearth::warn "no NVIDIA driver detected. Install one for your GPU first"
      hearth::warn "(e.g. 'sudo ubuntu-drivers install' or your cloud image's driver), then re-run."
    fi
    # Keep tmux/streams alive after ssh logout (some images kill user procs).
    sudo loginctl enable-linger "$(whoami)" 2>/dev/null || true
  else
    hearth::warn "no apt-get — install these yourself, then re-run with --skip-system:"
    hearth::warn "  base:     $(hearth::base_pkgs)"
    hearth::warn "  graphics: $(hearth::graphics_pkgs)"
    hearth::warn "  nvidia:   version-matched GL/NVENC/NVDEC/FBC userspace libs"
  fi
fi
hearth::verify_gpu || hearth::warn "continuing, but the GPU path is not confirmed"

# --- 2. miniconda -------------------------------------------------------------
if [ ! -x "$HEARTH_CONDA_DIR/bin/conda" ]; then
  hearth::log "installing miniconda to $HEARTH_CONDA_DIR"
  tmp="$(mktemp -d)"
  wget -q https://repo.anaconda.com/miniconda/Miniconda3-latest-Linux-x86_64.sh -O "$tmp/mc.sh"
  bash "$tmp/mc.sh" -b -p "$HEARTH_CONDA_DIR"
  rm -rf "$tmp"
  # Recent conda refuses channels until the ToS is accepted (non-interactive).
  "$HEARTH_CONDA_DIR/bin/conda" tos accept --override-channels \
    --channel https://repo.anaconda.com/pkgs/main || true
  "$HEARTH_CONDA_DIR/bin/conda" tos accept --override-channels \
    --channel https://repo.anaconda.com/pkgs/r || true
else
  hearth::ok "miniconda already present"
fi
# shellcheck source=/dev/null
source "$(hearth::conda_sh)"

# setuptools>=81 removed pkg_resources, which breaks flatdict==4.0.1 (an isaaclab
# dep) at build time — the installer then CONTINUES and only the extensions land,
# so `import isaaclab` fails later. Constrain setuptools inside every pip build.
CONSTRAINT="$HEARTH_ROOT/pip-constraint.txt"
echo "setuptools<81" > "$CONSTRAINT"
export PIP_CONSTRAINT="$CONSTRAINT"
export OMNI_KIT_ACCEPT_EULA=YES   # skip the interactive NVIDIA EULA prompt

# --- 3. the `hearth` env (Isaac Sim + Isaac Lab) ------------------------------
if ! hearth::conda_env_exists hearth; then
  hearth::log "creating conda env 'hearth' (python $HEARTH_PY_VERSION)"
  conda create -y -n hearth "python=$HEARTH_PY_VERSION"
fi
conda activate hearth
hearth::log "installing torch $HEARTH_TORCH (cu128) + Isaac Sim $HEARTH_ISAACSIM"
pip install -U "torch==$HEARTH_TORCH" "torchvision==$HEARTH_TORCHVISION" --index-url "$HEARTH_TORCH_INDEX"
pip install "isaacsim[all,extscache]==$HEARTH_ISAACSIM" --extra-index-url https://pypi.nvidia.com

if [ ! -d "$HEARTH_ISAACLAB_DIR/.git" ]; then
  hearth::log "cloning Isaac Lab $HEARTH_ISAACLAB_REF"
  git clone https://github.com/isaac-sim/IsaacLab.git "$HEARTH_ISAACLAB_DIR"
fi
git -C "$HEARTH_ISAACLAB_DIR" fetch --tags --quiet || true
git -C "$HEARTH_ISAACLAB_DIR" checkout "$HEARTH_ISAACLAB_REF"
# Install the flatdict dep explicitly first (under the setuptools<81 constraint),
# then let the IsaacLab installer run. --install re-pins torch to cu128 itself.
pip install flatdict==4.0.1
( cd "$HEARTH_ISAACLAB_DIR" && ./isaaclab.sh --install )
python -c "import isaaclab; print('isaaclab', isaaclab.__version__)"

hearth::log "installing the hearth package (editable) into the hearth env"
pip install -e "$HEARTH_REPO"

# --- 4. the `lerobot` env (dataset conversion) --------------------------------
if [ "$SIM_ONLY" -eq 0 ]; then
  if ! hearth::conda_env_exists lerobot; then
    hearth::log "creating conda env 'lerobot' (python $HEARTH_PY_VERSION, lerobot $HEARTH_LEROBOT)"
    # A mid-flight pip kill on NFS leaves corrupted packages; if this env ever
    # looks broken, `conda env remove -n lerobot` + re-run rather than repairing.
    conda create -y -n lerobot "python=$HEARTH_PY_VERSION"
    conda activate lerobot
    # lerobot 0.4.4 pulls its own numpy 2 / torch — do NOT reuse the hearth pins.
    PIP_CONSTRAINT= pip install "lerobot==$HEARTH_LEROBOT"
    conda activate hearth
  else
    hearth::ok "conda env 'lerobot' already present"
  fi
fi

# --- 5. done ------------------------------------------------------------------
hearth::log "verifying the install"
./doctor.sh || hearth::warn "doctor reported issues — see above"
cat <<EOF

${_c_green}bootstrap complete.${_c_off}
  activate sim:     source "$(hearth::conda_sh)" && conda activate hearth
  activate convert: source "$(hearth::conda_sh)" && conda activate lerobot
  smoke test:       cd "$HEARTH_ISAACLAB_DIR" && OMNI_KIT_ACCEPT_EULA=YES \\
                      ./isaaclab.sh -p scripts/tutorials/00_sim/create_empty.py --headless

If this box has a persistent volume that already carries the caches, run
setup/restore.sh instead next time — it is the ~5-minute fast path.
EOF
