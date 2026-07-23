---
title: Plan b — complete the pour task & ship the dataset
status: active
owner: hearth-team
updated: 2026-07-23
parent: dataset-generation-plan.md
superseded_by: 
---

# Part B — plan to COMPLETE the pour task and ship a dataset

> **Summary.** The live pour plan: finish the pour task (kitchen HDRIs, reorient for handled cups, task-fidelity randomization) and ship the pour dataset. v03 is shipped; the next improvement is clear-zone-edge targeting + a more robust tilt.

**Owner-written handover for the next session (created 2026-07-23).**

**Read first, in order:** [`../../status.md`](../../status.md) → the pour task's
report [`pouring-report.md`](pouring-report.md) (current state + salvaged
learnings) → this file. This file is the *forward* plan; the report is the state.

This plan finishes the pour task and ends in a **generated, audited pour
dataset**. It is ordered cheapest-first so early wins land even if the session
runs short.

---

## Where we are (end of session 7)

**Working and verified:**
- Pour physics solid: cup_0000 seed-5 = 97.1% transfer, 0 timeouts, reproducible.
- Realism scene renders correctly (grounded counter + pedestal, PBR floor/table,
  ceramic cups, HDRI dome, 2–4 visual-only props).
- Mass balance validated; spill is now a trustworthy **delta** over a pre-pour
  baseline. Item-3 bands applied (`≤2% poured` / `2–15% spilled_minor` /
  `≥15% spilled`), `tests/test_pour_outcome.py` 12/12.
- Fluid colour done: 8 named drinks (coffee, espresso, tea, orange_juice,
  cranberry, milk, limeade, water_tint), sampled per episode, recorded.
- Reel `media/pour-v2/pour-reel-v2.mp4` (8 clips, random handleless pool, 50% keep).

**The gaps this plan closes** (all confirmed by reading the code, not guessed):
1. Backdrop is rarely a kitchen (HDRI filter too broad).
2. Handled cups (~58% of the registry) are excluded — REORIENT never built.
3. `POUR_START_JOINT6` override is probably vestigial after the side grasp.
4. **No task-fidelity randomization** — cup pose, scale, mass, friction and the
   dataset cameras are all FIXED every episode. This is the biggest gap for a
   training set and is not yet on anyone's list.
5. The shipped `hearth-pour-cup-v0` predates the side grasp, realism, the physics
   fix AND the spill fix — it must be regenerated.

---

## Critical context that MUST survive (do not re-derive)

1. **No ManagerBased env / no event manager.** A `SimulationContext` freezes the
   PBD solver (issue #2004). Scene built + stepped manually via `omni.physx`;
   `omni.physics.tensors` gives DOF state + Jacobians; Isaac Lab's
   `DifferentialIKController` is reused as pure math. **Every randomization axis
   is hand-applied in `pour_scene.py`/`run_pour.py`** — there are no event terms.
2. **`carb.settings.set("/app/player/playSimulations", False)` is load-bearing**
   (already in `run_pour.py`). Without it every rendered frame double-steps
   physics. Do not remove.
3. **Tensor views bind only AFTER physics runs** — warmup steps, THEN
   `create_simulation_view`.
4. **CLI defaults override dataclass defaults.** `run_pour.py` passes
   `--side_frac`/`--standoff`/etc. explicitly. Editing `PourCfg` alone is a no-op.
5. **A green `STAGE_RESULT` says nothing about the image.** Two session-7 bugs
   had perfect physics and a broken render. **Render and look at every scene change.**
   Props are TRANSLATE-ONLY (they carry their own `xformOpOrder`); do not add
   scale/rotate. `ComputeWorldBound` lies for `Cube` prims — trust the render.
6. **Instance restore: DETECT the driver version** (last two images shipped 570,
   not 580) and expect the apt-userspace-vs-kernel mismatch → full driver +
   reboot. Recipe in `../../dataset-generation/environment.md`. A10 is **$1.29/h**. Terminate via the
   Lambda API (`~/.config/lambda/api_key`) after the pre-terminate checklist.

### Known-good pour config (do not re-derive)

`side_grasp=True`, `side_pitch_deg=40`, `side_grasp_frac=0.50`,
`pre_grasp_standoff=0.08`, `tilt_deg=150`, `tilt_rate_dps=40`, `hold_s=3.0`,
`grip_force=40` N, `timeout_s=6.0`, `cup_scale=0.65`, `substeps=4`.
**Fill dominates difficulty**; target should be ≥0.95× the source's top radius.

---

## Phase 1 — quick wins (cheap, do first, ~½ instance session)

### 1a. Curate the HDRI pool to real kitchens
**Why:** the pour dome draws from an 11-HDRI "domestic" filter of which only
**3 are kitchen-tagged** (`kiara_interior`, `blinds`, `glasshouse_interior`); the
rest are lounges/restaurants and `lebombo` (outdoors). The lift/right datasets
were generated against a curated ~7-kitchen subset, which is why THEIR backdrops
are kitchens and ours are not.
**Where:** `add_realism()` in `pour_scene.py`, the `DOMESTIC` tag set (~line 560).
**Do:** narrow to the `kitchen` tag (optionally + `counter`), OR point at a
curated kitchen-only dir like the lift task's `HEARTH_HDRI_DIR`. Then also lift
the camera so the backdrop is more than a strip — the showcase cam looks down at
the table, so the floor dominates and the HDRI is barely in frame. **Judge by eye.**

### 1b. Test whether `POUR_START_JOINT6` is still needed
**Why:** `pour_scene.py:67` overrides `panda_joint6` (DOF index **[5]**) start
from `3.037`→`2.0`. Its justification is entirely the OLD top-down saturation
story, which the side grasp made obsolete: the tilt is now meant to be a ROLL
about `panda_joint7` (index **[6]**), so index [5] shouldn't need the headroom.
**Do:** run side-grasp on cup_0000 seed 5 with `POUR_START_JOINT6 = 3.037` (match
the lift/right datasets), same everything else. Log the per-DOF trace during TILT
(add a print of `get_dof_positions()[0]` at the `i % 100` block). If transfer and
timeouts are unchanged, **delete the override** so the pour start pose matches the
other tasks. If it regresses, document the real reason in the constant's comment.

---

## Phase 2 — REORIENT task (the big one; unblocks ~58% of the registry)

**Why handled cups pour 0%:** the handle fouls the perpendicular side grasp /
the pour. `--handleless_only=True` in `make_pour_reel.py` and `run_pour_batch.py`
is a WORKAROUND, not a decision — it drops handled cups before an episode runs.
Building REORIENT is what removes that filter, and it was a planned deliverable of
this phase.

**Already in place:**
- `stages.py`: `STAGE_REORIENT=1` and `reorient_succeeded(handle_yaw_deg,
  target_yaw_deg)` with a 30° tolerance.
- The handle is always at the cup's LOCAL +x (`meshgen.py`), so its world azimuth
  is just the cup's yaw — no perception needed, read it from the cup pose.
- The handle-aware GRASP yaw already exists (fingers close on the handle-free
  axis); that fixed *lift* for handled cups. REORIENT is the missing motion.

**Build:** a new stage before LIFT — grasp the cup (top-down is fine here) →
rotate it about its own vertical axis so the handle azimuth points AWAY from the
target → set it down → release → then the normal side-grasp lift + pour follow.
**Make it CONDITIONAL:** skip entirely when the handle is already clear of the
grasp/pour axes, so handleless cups (~40%) cost nothing.

**Where:** add states to `pour_controller.py` (mirror the existing state machine),
gate on `src_handle` which `run_pour.py` already computes and passes via
`set_cup_meta`. Wire the stage transition into `stages.py`'s `STAGE_OF_STATE`.

**Exit:** an 8-cup gate INCLUDING both handled cups passes lift+pour, plus a
success video of a handled-cup pour. Expect several iterations — every new
manipulation stage in this project has taken a few passes past silent failures.

---

## Phase 3 — task-fidelity randomization (required for a real dataset)

**Why:** the appearance axes (HDRI, floor, table, light, cup colour, props) are
randomized, but **every axis that changes the TASK is fixed**: cup spawn pose
(`source_xy`/`target_xy` hardcoded), cup scale (0.65), cup mass, cup/finger
friction, and the DATASET cameras (front + wrist are bolted; only the showcase
cam is jittered). A policy trained on this generalizes over wallpaper, not over
where the cup is or how big it is. The lift/right datasets randomize all of these.

**Do (all hand-applied, no event manager):**
- **Cup spawn pose** — jitter `source_xy`/`target_xy` within a small reachable
  region (keep the source graspable and the target under the pour arc). Record
  per episode. This is the single most important axis.
- **Cup scale** — sample 0.55–0.72 like lift/right (NOTES week 2: capped 0.82 for
  gripper width). The cavity already scales with it (`_scaled_params`).
- **Cup mass / friction** — sample and apply to the cup rigid body / physics
  material; record.
- **Dataset camera jitter** — port the pose jitter onto the `front`/`wrist`
  render cameras in `run_pour.py` (the showcase-cam jitter added in session 7 is
  the pattern; the recorded cams need the same so training frames vary).
- Add every axis to the recorded params so it is filterable.
**Re-run the gate after each axis** — pose/scale changes can break the grasp.

---

## Phase 4 — generate + audit + card the dataset

**Prereqs:** Phases 2–3 landed (or explicitly scope the set to handleless-only
and say so on the card).

1. **Regenerate** with `run_pour_batch.py` — **2 workers is the tested-safe max**
   (4–5 starve the renderer → black/frozen episodes; NOTES session 5). Throughput
   is ~12–17 eps/hr and does NOT parallelize (GPU-bound on rendering). Size
   accordingly: ~1k eps ≈ 14 GPU-hours at 256²×2 cams.
2. **Record the full particle balance per step**, not just `in_target`+old
   `spilled` — the new spill labels need `on_table`/baseline in the intermediates
   or they can't be recomputed offline (NOTES session 6 flagged this).
3. **Resolve the `alignment_gripper` audit flag** — the shipped set dropped 70.8%
   of episodes to it, suspected a subsampling artifact (`--record_every 3` vs the
   audit's dense-50fps assumption) but UNVERIFIED. Either `--record_every 1` and
   re-audit, or teach `audit_intermediates` the subsampling factor. Do NOT assume
   it's benign.
4. **Audit** (`--audit require` at conversion + stage-2 audit on NFS), sync to
   Mac, rebuild the viewer.
5. **Write the card** (`dataset-pour-cup.md` exists — update, don't recreate).
   State on it: the pinned solver config `(substeps=4, solver_iters=16,
   contact_offset)` is part of the TASK DEFINITION; `spilled`/`missed_target` are
   the most solver-sensitive labels; spill is a delta over a per-episode baseline;
   and the real per-population success rate (sample the population you claim to
   describe — the 8-cup gate historically overestimated by ~26 pts).

---

## Also queued / leads worth chasing

- **cup_0012 poured 91% at fill 0.666** (session-7 reel), contradicting session
  6's "cup_0012 fails at every fill". The "cups that never pour" investigation is
  stale — re-run against current code.
- The key SphereLight renders as a visible white ball; `visibleInPrimaryRay` is a
  no-op here. Fix = keep the light out of frame, or find the working attribute.
- `scene_contact_sheet.py` short runs render before materials load — QA frames
  must come from real (~1150-step) episodes.

## Liquid colour — DONE, do not redo

8 named drinks in `FLUID_COLORS` (coffee, espresso, tea, orange_juice, cranberry,
milk, limeade, water_tint), sampled per episode, recorded as `fluid_color`, cup
colours pushed away from the liquid. Owner confirmed this set is sufficient.

## Suggested order

1. Phase 1 (1a HDRI kitchens + 1b joint6 test) — cheap, visual + a possible
   cleanup, both a fraction of a session.
2. Phase 2 (REORIENT) — the largest, most iterative; start it early in a fresh
   session with full time budget.
3. Phase 3 (task randomization) — needed before any dataset is worth training on.
4. Phase 4 (generate + audit + card) — the deliverable. Interleave generation in
   the background while Phase 2/3 gate work happens, per CLAUDE.md instance rules.

**Leave everything uncommitted; the user commits personally.**
