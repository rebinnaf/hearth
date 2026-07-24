# SO-101 bring-up — instance runbook

Everything here needs the GPU instance (Kit). Restore the instance first per
`markdowns/reference/environment.md`, then `conda activate hearth` and
`export OMNI_KIT_ACCEPT_EULA=YES`. Run inside tmux. Paths assume the repo at
`$HEARTH_REPO` and IsaacLab at `$ISAACLAB` (default `/lambda/nfs/hearth/IsaacLab`).

## 1. Import URDF -> USD  (B step 2)

```bash
HEARTH_REPO=$HEARTH_REPO bash hearth/scripts/so101/import_urdf.sh
```

Produces `assets/so101/so101.usd` and runs `verify_usd.py` (asserts the 6 joints +
`gripper_frame_link` survived; prints jaw geometry). **No `--merge-joints`** — see
the script header. Expect `VERIFY_OK`.

## 2. SO-101 spawn smoke in the lift scene  (B step 5 stand + C step 9 SO-101 gate)

```bash
python hearth/tasks/lift_cup/run.py --robot so101 --num_envs 1 --headless
```

`--robot so101` forces `--smoke`: reset + 60 zero-action steps, asserts the arm
stays finite/bounded. Expect `[so101-smoke] PASS`. Tune `SO101_CFG` gains / home
pose in `hearth/tasks/lift_cup/so101/env.py` if it drifts or oscillates, then
re-run. (A short clip: add `--video /tmp/so101_smoke`.)

## 3. Franka no-regression gate  (C step 9 — the hard M2 gate)

The refactor (hearth/scene composables + RobotFacts + franka/ subdir) is
**unverified on Mac** — Isaac can't import there. This is where it is proven.

```bash
# offline suite (GPU-free; also runnable in the lerobot env)
python tests/test_paths.py && python tests/test_outcome.py && \
python tests/test_pour_outcome.py && python tests/test_righting_math.py && \
python tests/test_righting_outcome.py && python tests/test_cupgen.py

# Franka smokes — must behave exactly as before the refactor
python hearth/tasks/lift_cup/run.py --headless --num_envs 8 --episodes 20         # lift
python hearth/tasks/right_cup/run.py --headless --num_envs 8 --episodes 20        # right
python hearth/tasks/pour_cup/run.py --headless --num_envs 4 --episodes 8          # pour
```

Pass = tests green **and** the three Franka success rates match the pre-refactor
baselines (lift/right/pour reports under `markdowns/milestones/`). Any delta means
the extraction changed the RNG stream or wiring — bisect the `hearth/scene/`
assembly order.

## 4. Before terminating

Copy the new USD back so it survives termination, then run the pre-terminate
checklist in `environment.md` (kill tmux, re-rsync caches, terminate):

```bash
cp $HEARTH_REPO/assets/so101/so101.usd /lambda/nfs/hearth/instance-state/so101.usd
```
