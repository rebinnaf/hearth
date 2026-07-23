---
title: Plan b — pouring, next-session worklist
status: superseded
owner: hearth-team
updated: 2026-07-22
parent: dataset-generation-plan.md
superseded_by: pouring-plan.md
---

# Part B — next session handoff (6 items)

> **Summary.** A next-session worklist for the pour task (cup look, reorient for handled cups, spill thresholds, richer scene, fluid colour).

**State** (superseded): superseded — folded into the plan below.

**Next steps:** none — superseded by pouring.md.

**Read first:** [`../../status.md`](../../status.md) and the pour report
[`pouring-report.md`](pouring-report.md). This file is a superseded task list.

## ⚠️ STATUS OF EACH ITEM IN THE WORKING TREE (verified 2026-07-22)

Some of this is **already implemented and uncommitted** — verify before redoing:

| item | status | evidence |
|---|---|---|
| 1. Cup materials | ✅ **DONE** | glazed-ceramic OmniPBR finish in `add_realism()`; `wired["cup_finish"]` |
| 2. Reorient task | ❌ not started | no `REORIENT` in `pour_controller.py` |
| 3. Spill ≤ 2% | ❌ not started | still `0.15` in `pour_success.py` + `outcome.py` |
| 4. Scene randomness | 🟡 **PARTIAL** | key light ported + `--cam_jitter` added; **still a bare `UsdGeom.Cube` table** |
| 5. Fluid colour | ✅ **DONE** | `FLUID_COLORS` (8 drinks) + `sample_fluid_color()`, recorded per episode |
| 6. Null-space posture | ❌ not started | no posture term in the IK call |

**Nothing below has been validated on an instance since these edits.** Run one
episode first and confirm it still pours before building on top.

### UPDATE — session 7 ran all of this on an instance (2026-07-22)

The table above was written from the working tree; these are the **verified**
results. Full write-up in NOTES session 7.

| item | verified state |
|---|---|
| mass balance | ✅ **VALIDATED** — buckets sum to N. Old `spilled()` reads 0.0% while 2.9% is genuinely on the table |
| 1 | ✅ confirmed by eye — cups now carry a specular highlight and read as glazed |
| 3 | ✅ **DONE** — unblocked once delta data existed; bands set from the reel, not guessed. `tests/test_pour_outcome.py` 12/12 |
| 4 | ✅ upgraded to done — the table is *still* a `UsdGeom.Cube`, but full-height to the floor with a robot pedestal and a PBR bind, and it renders as a proper counter. The old 5 cm slab and the robot base visibly floated. Also fixed: the floor axis was **dead** (keyed off `WoodFloor*` = exactly one set) |
| 6 | ❌ still not started |

**Item 3 — how it got unblocked.** The raw `on_table` figure is dominated by
**settling loss**: liquid ejected over the rim before the robot moves, and the
identical count appears in episodes where the grasp failed and the cup never
moved. It is **per-episode cup geometry, 0.00-3.60%**, not a constant. Spill is
now a **delta** over a pre-pour baseline (`--spill_baseline_step`, default 150);
`max_spill = 0.02` on the raw level would have failed **100% of episodes on an
artifact**. Bands were then set from 8 real delta measurements
(0.00/0.00/0.00/0.79/6.25/7.00/8.60/11.54 %), giving `<=2%` / `2-15%
spilled_minor` / `>=15% spilled`.

**The clause fired for the first time ever:** two reel episodes cleared the 60%
transfer bar and failed on spill >15% — under the old metric both would have
been labelled successful pours (2 of 16 = 12.5% mislabelled).

**Next session starts with item 2 (reorient)** — it is now the only unstarted
item of the original five, and it unlocks ~60% of the registry.

**Two silent scene bugs, both with perfect physics** — worth knowing before
touching `add_realism()`:
* Distractor props fouled the arm's **links** (which sweep far wider than the
  TCP): 97.1% transfer became a total grasp failure. Props are now visual-only.
* Per-prop `SetScale`/`SetRotate` destroyed the **entire render** — flat teal
  void, no table/floor/cups — while the pour still logged **98% transfer**. The
  referenced prop asset carries its own `xformOpOrder`, so layering ops on it
  corrupts the transform. Props are **translate-only**; do not "improve" it.
* New `HEARTH_SKIP=floor,table,cups,props,hdri` env switch bisects `add_realism`.
* **`ComputeWorldBound` lies for `Cube` prims** (returns the untransformed
  extent). It led me to wrongly conclude the table was a 2 m cube at the origin.

**The recurring lesson, now paid for twice in one session: a green
`STAGE_RESULT` says nothing about the image. Render and look.**

---

## Context the new session MUST have before touching anything

1. **This task does NOT use a ManagerBased env.** An initialised
   `SimulationContext` freezes the PBD particle solver (nine configs tested;
   matches IsaacLab issue #2004). The scene is built and stepped manually via
   `omni.physx`; `omni.physics.tensors` supplies DOF state + Jacobians; Isaac
   Lab's `DifferentialIKController` is reused as pure math. **Consequence: no
   event manager** — randomization is applied directly in `pour_scene.py` /
   `run_pour.py`.
2. **`carb.settings.set("/app/player/playSimulations", False)` is load-bearing.**
   Without it, `simulation_app.update()` steps physics ON TOP of our manual
   `simulate()` calls and every rendered frame corrupts the trajectory (96.9% vs
   ~52% transfer, same seed). Already set in `run_pour.py` — do not remove.
3. **Tensor views only bind AFTER physics is running.** Step a few times, THEN
   `create_simulation_view` / `create_articulation_view`, or it silently returns
   `None`.
4. **Instance restore: DETECT the driver version**, do not hardcode 580 — the
   image ships different versions (last one was 570) and a mismatch gives NO GPU
   at all. Recipe in `../../dataset-generation/environment.md`.
5. **CLI defaults override dataclass defaults.** `run_pour.py` passes
   `--side_frac`/`--standoff`/etc. explicitly into `PourCfg`. Editing the
   dataclass alone does nothing. This cost a whole gate run.
6. **Terminate the instance when done** (pre-terminate checklist in `../../dataset-generation/CLAUDE.md`).
   A10 is **$1.29/h**, not the $0.75 in older docs.

### Known-good pour config (do not re-derive)

`side_grasp=True`, `side_pitch_deg=40`, `side_grasp_frac=0.50`,
`pre_grasp_standoff=0.08`, `tilt_deg=150`, `tilt_rate_dps=40`, `hold_s=3.0`,
`grip_force=40` N, `timeout_s=6.0`, `cup_scale=0.65`, `substeps=4`.
Gate: LIFT 6/6, POUR 4/6. Random handleless pool: ~25-35%.
**Fill fraction dominates difficulty** — within cup_0040, 0.34 -> 3% but
0.60 -> 92%; too full also fails (cup_0001 at 0.735 -> 0%).

---

## ⚠️ DO THIS FIRST — validate the mass balance (blocks item 3)

`classify_particles()` in `hearth/tasks/pour_cup/fluid.py` is **written but never
run**. Until it is validated, **every spill number in the project is untrustworthy**:
`spill_frac` read 0.0% on all 7 reel episodes while 0.6-10% of the liquid was
unaccounted for, so `pour_success`'s `spill <= 15%` clause has never actually
been exercised.

Run one episode, read the `PARTICLE_BALANCE` line, confirm the four buckets sum
to N and see whether `on_table` is materially non-zero. **Item 3 is meaningless
until this is done.**

---

## 1. Cups should look like the NVIDIA mugs

**Problem:** registry cups are flat-coloured solids of revolution with no surface
detail; the distractor props next to them (`sm_mug_b1/c1.usd`) are NVIDIA's
authored, textured assets, so ours read as obviously synthetic.

**Where:** `add_realism()` in `hearth/tasks/pour_cup/pour_scene.py` currently
binds a flat `diffuse_color_constant` per cup.

**Options, cheapest first:**
* **(a) Ceramic material pass** — bind OmniPBR with a ceramic look (low
  roughness ~0.2, slight specular, subtle normal/roughness map) instead of a flat
  colour. Keeps all 300 cups.
* **(b) Mix in the NVIDIA mugs as real cup assets.** They are already
  physics-ready via `hearth/scripts/build_cup_asset.py --mug <Props/...>` (that
  is how the distractor props were built). Gives a few genuinely
  authored-looking cups but loses registry diversity — use as a *fraction* of
  episodes, not a replacement.
* **(c) Texture the procedural cups at generation time** in
  `hearth/assets_gen/usd_author.py` (UV + material). Most work, best result,
  regenerates the registry.

**Recommend (a) + (b) mixed.** Validate by eye on a render, not by numbers.

## 2. Reorient task for handled cups — NOT yet implemented

**Correction:** what IS implemented is the **handle-aware grasp yaw** — the
handle always sits at the cup's LOCAL +x (`hearth/assets_gen/meshgen.py`), and
the fingers now close on the handle-free axis. That fixed **lift** for handled
cups (cup_0005 lifts). **The reorient task itself does not exist**, and handled
cups still **pour at 0%** (cup_0005, cup_0010) — which is why the reel is
handleless-only and ~60% of the registry is excluded.

**Build stage 1 REORIENT:** grasp -> rotate the cup about its own axis so the
handle azimuth points AWAY from the target -> place -> release. Then the normal
lift + pour follow.

**Already in place:** `hearth/tasks/pour_cup/stages.py` has `STAGE_REORIENT` and
`reorient_succeeded(handle_yaw_deg, target_yaw_deg)` with a 30° tolerance.
Make it **conditional** — skip when the handle is already clear, so handleless
cups (~40%) cost nothing.

**Exit:** 8-cup gate INCLUDING handled cups, plus a success video.

## 3. Tighten spill: success `<= 2%`, keep 15% as a failure label

**Blocked on the mass-balance validation above.** Changing a threshold on a
measurement that always reads 0 achieves nothing.

**Then edit both, and keep them in step** (the audit cross-checks them):
* `hearth/utils/pour_success.py` -> `PourSuccessCfg.max_spill: 0.15 -> 0.02`
* `hearth/data/outcome.py` -> `PourOutcomeCfg.spill_frac`

**Proposed label bands** (user's intent — 15% is a good *failure* label):
| spill | outcome |
|---|---|
| <= 2% | clean pour (success) |
| 2-15% | `spilled_minor` |
| >= 15% | `spilled` (clear failure) |

Add `spilled_minor` to `POUR_OUTCOMES` and to `tests/test_pour_outcome.py`
fixtures. Expect the success rate to DROP once spill is measured properly —
that is the point.

## 4. Scene randomness is too basic

**Problem:** every episode is the same plain white slab on a wooden floor; only
the countertop texture changes. The lift/righting scenes look far better.

**What the pour scene has:** HDRI dome, PBR floor, PBR table (+0.3 tablecloth),
2 props, per-cup colours.

**What it is missing vs `hearth/tasks/lift_cup/`:**
* **A real table asset** — ours is a bare `UsdGeom.Cube`. The lift task uses a
  proper table with geometry and edges.
* **Per-episode key light** — port `randomize_key_light` from
  `lift_cup/events.py` (intensity 5k-80k, colour temp 3000-7500 K, position
  jitter). Currently one fixed distant light.
* **Camera pose jitter** — `randomize_camera_pose` (pos + rot jitter). Our
  camera is bolted in place, so every episode frames identically.
* **More distractors** — 2 currently; lift uses disjoint y-bands to keep them
  out of the working area.
* **Check the HDRI is actually visible in frame** — it is loaded per episode but
  the backdrop may be off-camera, which would make scenes look identical.

All of these are ordinary USD calls; **none require the event manager** (that
was the mistaken assumption that produced the bare scene in the first place).

## 5. Random fluid colour

**Where:** `FluidCfg.color` in `hearth/tasks/pour_cup/fluid.py` is fixed at
`(0.55, 0.27, 0.10)`; `add_fluid_system()` writes it to
`diffuse_color_constant`.

**Do:** sample per episode in `run_pour.py` (same rng as `fill_frac`), pass into
`FluidCfg`, and **record it in params** like every other axis. Suggested palette
— coffee, tea, juice, milk, water-tint — rather than uniform RGB, so the liquid
always reads as a plausible drink. Keep it visible against the cup colour (cup
colours are already randomized, so avoid drawing both near-identical).

## 6. (user-spotted) The arm moves more than it should during TILT

**Observation:** joints other than the wrist turn while the cup is being tilted.

**Part of this is REQUIRED, and should not be "fixed":** the tilt rotates the cup
about its **rim**, not about the gripper, so the pouring spout stays over the
target. The grasp point sits ~0.04 m below the rim, so a 150° rotation about the
rim sweeps the gripper through an arc — the EE position must translate up to
~8 cm. Rotating about the TCP instead (pure wrist rotation, arm stationary) would
swing the rim ~4 cm off, larger than the target cup's ~2.6 cm radius, and the
pour would miss. The cup also approaches from BESIDE the target rather than
tilting in place because an upright source cup directly over the target would
intersect it.

**Part of it is probably NOT required.** The Franka is 7-DOF and therefore
redundant: a whole null space of arm configurations gives the same EE pose. Isaac
Lab's `DifferentialIKController` with `ik_method="dls"` has **no posture /
null-space term**, so the elbow and shoulder are free to drift while tracking the
EE. That looks exactly like "turning other joints for no reason".

**Note on which joint:** with the SIDE grasp the tilt is a roll about **joint7**
(flange/tool axis). `joint6` is the wrist pitch that does the tilting in a
TOP-DOWN grasp, and its ~41° of usable headroom is what capped effective tilt at
105-112° before the side grasp.

**To settle it (not yet measured):** log per-joint deltas across the TILT state
and compare against the joint motion actually implied by the commanded EE
trajectory. If the residual is large, add a null-space posture term biasing the
arm toward `DEFAULT_JOINT_POS`, which should also improve IK repeatability and
reduce the chance of drifting into the joint limits that caused the original
saturation.

---

## Suggested order

1. **Mass-balance validation** (blocks 3, and tells us if past spill labels are salvageable)
2. **5 — fluid colour** (trivial, immediate visual payoff)
3. **1 — cup materials** and **4 — scene randomness** (both visual, validate together on one render)
4. **3 — spill thresholds + label bands** (after 1)
5. **2 — reorient task** (largest; unlocks ~60% of the registry)
6. **6 — null-space posture term**, if the per-joint measurement shows real drift

Then: **regenerate the dataset.** `hearth-pour-cup-v0` predates the side grasp,
the realism scene AND the physics fix, and its trajectories were recorded with
the double-stepping bug — see the warning at the top of `dataset-pour-cup.md`.
