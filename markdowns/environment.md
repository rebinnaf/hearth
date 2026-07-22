# Environment Setup — exact steps actually run

Every command run on the cloud instance goes here, including deviations from the official docs. Goal: a fresh instance can be rebuilt from this file alone.

## Cloud instance

- Provider: Lambda Labs (RunPod payment failed; may revert to RunPod A6000 @ $0.49/hr for week-4 bulk runs if payment gets fixed)
- GPU: NVIDIA A10 (24 GB), ~$0.75/hr — 30 vCPU, 222 GB RAM, 1.4 TB local NVMe (ephemeral!)
- OS image: plain Ubuntu 22.04.5 LTS — **no Lambda Stack / no NVIDIA driver preinstalled** (deviation from expectation; driver installed manually, see below)
- Driver: 580.159.03 (CUDA 13.0), package `nvidia-driver-580-server`
- Persistent filesystem: `hearth`, mounted at `/lambda/nfs/hearth` (elastic size, ~$0.20/GB/mo). **Anything durable lives here** — instance-local disk is lost on termination.
- SSH: `ssh ubuntu@<instance-ip>` (IP changes per instance; key = local `~/.ssh/id_ed25519`)
- Firewall: default (SSH only). WebRTC livestream ports to be opened day 3–4, restricted to home IP.

## Install steps — 2026-07-02/03 (Day 0/1)

```bash
# base packages
sudo apt-get update
sudo apt-get install -y tmux ffmpeg git ubuntu-drivers-common

# NVIDIA driver (image shipped with none; ubuntu-drivers recommended 595,
# we chose 580-server = production branch, > required 535, avoiding newest branch)
sudo apt-get install -y nvidia-driver-580-server
sudo reboot
nvidia-smi   # verify: A10, driver 580.159.03, CUDA 13.0
```

## Isaac install — 2026-07-03 (Day 1)

Version pins (from Isaac Lab v2.3.2 official pip-install docs, checked 2026-07-03):
- Python **3.11** · torch **2.7.0** / torchvision 0.22.0 (cu128) · Isaac Sim **5.1.0** · Isaac Lab **v2.3.2** (latest stable; deliberately NOT v3.0.0-beta* — that's the experimental Newton line)
- Deviation note: docs page mis-renders the extras index as `docs.nvidia.com`; correct one is `https://pypi.nvidia.com`.

Everything durable installs under `/lambda/nfs/hearth` (conda, IsaacLab clone, pip cache) so it survives instance termination. Full script: `/lambda/nfs/hearth/install-isaac.sh`, log: `install.log`. Summary:

```bash
export PIP_CACHE_DIR=/lambda/nfs/hearth/.pip-cache
wget https://repo.anaconda.com/miniconda/Miniconda3-latest-Linux-x86_64.sh
bash miniconda.sh -b -p /lambda/nfs/hearth/miniconda3
# DEVIATION: recent conda requires accepting ToS before channels work,
# otherwise `conda create` fails with CondaToSNonInteractiveError:
conda tos accept --override-channels --channel https://repo.anaconda.com/pkgs/main
conda tos accept --override-channels --channel https://repo.anaconda.com/pkgs/r
conda create -y -n hearth python=3.11 && conda activate hearth
pip install -U torch==2.7.0 torchvision==0.22.0 --index-url https://download.pytorch.org/whl/cu128
pip install "isaacsim[all,extscache]==5.1.0" --extra-index-url https://pypi.nvidia.com
git clone https://github.com/isaac-sim/IsaacLab.git && cd IsaacLab && git checkout v2.3.2
sudo apt-get install -y cmake build-essential
./isaaclab.sh --install
# DEVIATION: --install stops at an interactive NVIDIA EULA prompt (answer Yes).
# For unattended runs, set: export OMNI_KIT_ACCEPT_EULA=YES
# DEVIATION (silent failure!): core `isaaclab` pkg failed to install because its
# dep flatdict==4.0.1 can't build under setuptools>=81 (pkg_resources removed).
# The installer CONTINUED anyway and only the isaaclab_* extensions landed;
# symptom later: ModuleNotFoundError: No module named 'isaaclab'.
# Fix — constrain setuptools inside pip build envs, then rerun --install:
#   echo "setuptools<81" > /lambda/nfs/hearth/pip-constraint.txt
#   export PIP_CONSTRAINT=/lambda/nfs/hearth/pip-constraint.txt
#   pip install flatdict==4.0.1 && ./isaaclab.sh --install
# Verify with: python -c "import isaaclab; print(isaaclab.__version__)"  # 0.54.2
# NOTE: --install re-pins torch to 2.7.0+cu128 itself at the end — do not panic
# when the isaacsim step appears to uninstall the cu128 torch mid-install.
# Harmless warning at end about missing VSCode settings.json — cosmetic only.
```

## Day 3 instance (2026-07-11) — image variant change

- New A10 instances now ship a preinstalled NVIDIA driver (580.105.08, kernel `6.8.0-1046-nvidia`,
  pkg `nvidia-utils-580-server`) → **skip driver install + reboot** (~10 min saved).
- DEVIATION (renderer error): image has compute userspace only — **no `libnvidia-gl-580-server`**,
  so `/usr/share/vulkan/icd.d/` lacks `nvidia_icd.json`. Symptom: Isaac starts, then
  `[Error] [gpu.foundation.plugin] No device could be created.` Fix:
  `sudo apt-get install -y libnvidia-gl-580-server` (then vulkaninfo shows GPU0).
- DEVIATION (livestream black screen): same root cause — **no NVENC libs**. Client connects
  but shows black; log says `[carb.livestream-rtc.plugin] ... Couldn't initialize the capture
  device` and nothing listens on 49100. Fix:
  `sudo apt-get install -y libnvidia-encode-580-server libnvidia-decode-580-server libnvidia-fbc1-580-server`
- One-liner for fresh instances (covers both):
  `sudo apt-get install -y libnvidia-gl-580-server libnvidia-encode-580-server libnvidia-decode-580-server libnvidia-fbc1-580-server`
- **2026-07-15: the NVIDIA one-liner is NOT sufficient alone** — image variants also
  ship without the mesa/X11 userspace (libGLU!), which kills the RTX renderer AND
  MDL material loading (neuraylib). THE complete fresh-instance install is:
  ```bash
  sudo apt-get install -y \
    libnvidia-gl-580-server libnvidia-encode-580-server libnvidia-decode-580-server libnvidia-fbc1-580-server \
    libglu1-mesa libegl1 libxt6 libxi6 libxrandr2 libxinerama1 libxcursor1 \
    libsm6 libice6 libatomic1 libgomp1 libfreetype6 libfontconfig1 vulkan-tools
  # verify BEFORE launching anything (else: silent zombie processes, exit 137):
  # ldd .../isaacsim/extscache/omni.iray.libs-*/bin/iray/libneuray.so | grep "not found"  → empty
  ```
- Cache restore mapping (names under `/lambda/nfs/hearth/instance-state/`):
  `cache-ov → ~/.cache/ov`, `cache-nvidia → ~/.cache/nvidia`, `dot-nv → ~/.nv`.

## 2026-07-22 image variant — DRIVER VERSION VARIES, detect it

This image shipped kernel driver **570.148.08**, not 580. Installing the
hardcoded `580-server` userspace libs produced
`NVML_ERROR_LIB_RM_VERSION_MISMATCH: RM detects a driver/library version
mismatch`, `No device could be created`, and Vulkan silently falling back to
`llvmpipe` — i.e. **no GPU at all**, with Isaac reporting "CUDA libs are present,
but no suitable CUDA GPU was found".

**Restore must DETECT the version:**
```bash
VER=$(grep -oE "[0-9]+\.[0-9]+\.[0-9]+" /proc/driver/nvidia/version | head -1 | cut -d. -f1)
sudo apt-get install -y nvidia-utils-${VER}-server \
  libnvidia-gl-${VER}-server libnvidia-encode-${VER}-server \
  libnvidia-decode-${VER}-server libnvidia-fbc1-${VER}-server
# if apt's userspace minor differs from the loaded kernel module (570.195 vs
# 570.148), install the full driver and reboot so both agree:
sudo apt-get install -y nvidia-driver-${VER}-server && sudo reboot
# verify BEFORE launching anything:
nvidia-smi --query-gpu=name,driver_version --format=csv,noheader
vulkaninfo --summary | grep deviceName   # must NOT say llvmpipe
```

## System graphics libraries — REQUIRED on barebones images

```bash
# DEVIATION (hard crash!): plain Ubuntu server images lack OpenGL/X11 userspace
# libs. Symptom: renderer errors "Could not load ... libneuray.so:
# libGLU.so.1: cannot open shared object file", then
# "Failed to create neuray database scope 'rtx_scope0'" and the process
# dies with SIGKILL (exit 137) shortly after "simulation start". Fix:
sudo apt-get install -y libglu1-mesa libegl1 libxt6 libxi6 libxrandr2 \
  libxinerama1 libxcursor1 libsm6 libice6 libatomic1 libgomp1 \
  libfreetype6 libfontconfig1 vulkan-tools
# verify: ldd .../isaacsim/extscache/omni.iray.libs-*/bin/iray/libneuray.so
# must show no "not found" lines.
```

## 2026-07-15 image variant — two more quirks

- **This image kills user processes on ssh logout** (tmux server included — a
  detached stream died exactly 1 s after my ssh check exited, looking like a
  46-s "clean shutdown"). Fix, part of restore now:
  `sudo loginctl enable-linger ubuntu`.
- **Livestream black screen, NEW signature** (differs from the documented
  NVENC-libs case): port 49100 listens, client connects (its resize message
  appears in the log), encode libs installed, but no UDP media socket ever
  opens and the client shows black. UNRESOLVED — worked around by rendering
  MP4s instead (`run_grasp.py --video`). Next debugging ideas: check
  `omni.services.livestream.nvcf` vs older streamer extension, client version,
  `/app/livestream/allowDynamicResize` setting.

## GUI livestream (WebRTC) — working recipe

- Firewall (Lambda console, account-wide): TCP 49100 + UDP 47998, source = home IP/32.
- Client: "Isaac Sim WebRTC Streaming Client" (.dmg) on the Mac → connect to instance IP, port 49100.
- Launch any Isaac Lab script with env vars (NOT --kit_args — quoting dies through ssh/tmux,
  and AppLauncher reads PUBLIC_IP itself; --livestream 1 = public, 2 = LAN-only):
```bash
export LIVESTREAM=1 PUBLIC_IP=<instance-ip>
python scripts/environments/state_machine/lift_cube_sm.py --num_envs 1
```
- Plain Isaac Sim editor (no task) alternative:
  `isaacsim isaacsim.exp.full.streaming --no-window --/app/livestream/publicEndpointAddress=<ip> --/app/livestream/port=49100`

## Ops notes

- `pkill -f <pattern>` in a compound ssh command kills the ssh session itself if the
  pattern appears anywhere in the command string — bracket-trick the pattern
  (`lift_cube_s[m]`) AND run kills in a separate ssh call from launches.
- `timeout` on `./isaaclab.sh -p ...` leaks the python child; invoke `python` directly.
- Before terminating an instance: tmux kill-server, re-rsync ~/.cache/ov and ~/.nv
  to /lambda/nfs/hearth/instance-state/, then terminate from console.
- On a fresh instance, restore order: apt driver + graphics libs (above), rsync caches back,
  conda already on NFS — total ~15 min.

## lerobot install — 2026-07-13/14 (Week 3 Day 1): TWO-STAGE, separate env

**One-stage (lerobot inside the `hearth` env) is impossible.** Proven, not guessed:

- `isaaclab` 0.54.2 hard-requires `numpy<2` and `gymnasium==1.2.1`.
- `lerobot` 0.4.4 (v3 dataset format — the one we need) effectively requires numpy≥2;
  with numpy pinned to 1.26 pip backtracks to lerobot **0.3.3** (obsolete v2 format) AND
  downgrades gymnasium to 0.29.1, breaking isaaclab. Two independent conflict axes.
- Tried it live: the 0.3.3 install was rolled back to an exact `pip freeze` snapshot
  (`instance-state/hearth-env-before-lerobot-20260713.txt`); restore verified byte-for-byte
  (`ENV_RESTORED_EXACT`) + isaaclab import OK. Keep taking a freeze snapshot before any
  experimental pip install in the `hearth` env — it made the rollback trivial.

**Resolution: two-stage pipeline** (the week-3 plan's designed fallback):
- Sim (`hearth` env, torch 2.7.0+cu128, numpy 1.26) never imports lerobot.
- Dataset writing runs in a dedicated conda env **`lerobot`** on NFS:
  python 3.11, `lerobot==0.4.4`, torch 2.10.0+cu128, numpy 2.2.6.

Gotcha from the first (interrupted) attempt at this env: a pip install killed mid-flight
on NFS leaves *corrupted* packages (missing files, broken RECORD metadata — symptoms:
`ImportError ... (unknown location)`, `AttributeError: module 'httpx' has no attribute ...`).
Repairing package-by-package is whack-a-mole; `conda env remove` + recreate is the fix
(pip wheel cache makes the rebuild fast).

## Verification — Day 1

```bash
cd /lambda/nfs/hearth/IsaacLab
conda activate hearth && export OMNI_KIT_ACCEPT_EULA=YES
./isaaclab.sh -p scripts/tutorials/00_sim/create_empty.py --headless
# first launch caches extensions (~5-15 min); subsequent launches much faster
```
