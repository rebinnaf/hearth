#!/usr/bin/env bash
# SO-101 URDF -> USD import (bring-up M1 B step 2). INSTANCE ONLY (needs Kit).
#
# CRITICAL: no --merge-joints. The EE frame is the fixed-jointed `gripper_frame_link`;
# merging fixed joints would consolidate it away and we would lose the EE body.
# --fix-base: the arm is bolted down (not free-floating).
#
# Run from the IsaacLab checkout dir with the hearth env active, pointing at this
# repo's assets (adjust HEARTH_REPO):
#   conda activate hearth && export OMNI_KIT_ACCEPT_EULA=YES
#   HEARTH_REPO=/lambda/nfs/hearth/... bash hearth/scripts/so101/import_urdf.sh
set -euo pipefail

HEARTH_REPO="${HEARTH_REPO:-$(cd "$(dirname "$0")/../../.." && pwd)}"
ISAACLAB="${ISAACLAB:-/lambda/nfs/hearth/IsaacLab}"
URDF="$HEARTH_REPO/assets/so101/so101.urdf"
USD="$HEARTH_REPO/assets/so101/so101.usd"

echo "[so101] importing $URDF -> $USD"
"$ISAACLAB/isaaclab.sh" -p "$ISAACLAB/scripts/tools/convert_urdf.py" \
  "$URDF" "$USD" \
  --fix-base \
  --joint-target-type position \
  --headless

echo "[so101] import done -> $USD"
echo "[so101] verifying schema/joints..."
"$ISAACLAB/isaaclab.sh" -p "$HEARTH_REPO/hearth/scripts/so101/verify_usd.py" --usd "$USD" --headless
