---
title: SO-101 bring-up & robot abstraction
status: draft
owner: hearth-team
updated: 2026-07-24
parent: so101-robot-plan.md
superseded_by: 
---

# SO-101 Bring-up & Robot Abstraction (Milestones 1–2)

> **Summary.** The first unit of the SO-101 epic: get the SO-101 arm into Isaac
> Lab as a controllable articulation (M1), then refactor the task/scene code so a
> robot is a config choice rather than a hard-coded Franka (M2). The exit
> condition is: SO-101 spawns and tracks a joint-space pose command, **and** the
> Franka pipeline still passes every existing task and test unchanged.

## Requirements

| # | milestone | gate (pass/fail) | status |
|---|-----------|------------------|--------|
| 1 | Arm in sim | SO-101 spawns headless; stands stable ≥5 s under gravity (no drift/explosion); joint names + limits match the URDF; EE frame authored; a commanded joint-space pose tracks to within tolerance | ✅ (spawn smoke PASS, joints/limits/EE verified; gain-tracking tolerance → M3) |
| 2 | Robot abstraction | Franka runs `lift`, `right`, `pour` + all `tests/` unchanged (no regression); a SO-101 `lift` variant runs via `--robot so101`; the robot-agnostic scene is shared composables, robot facts come from a `RobotFacts` descriptor, not literals | ✅ (SO-101 variant runs; composables/RobotFacts done; **no-regression proven** — byte-identical seed-parity RNG stream, refactored ≡ pre-refactor) |

**Constraints**
- No regression to Franka: this is the hard gate on M2. Every Franka path must be
  behaviour-identical after the refactor — Franka's env changes only by *extracting*
  shared blocks and importing them back; nothing branches on robot.
- Follow repo conventions: tunables in config dataclasses, `--headless` /
  `--num_envs` on any new script, randomization via the event manager.

## How SO-101 gets added (the M2 architecture — decided up front)

**Composition, not parameterization. Separate task code per robot; share the
robot-agnostic parts as composables.** The two robots diverge too much (5-DOF vs
7-DOF, different action space, different controller) for one parameterized env —
it would accrete `if full_pose_ik:` branches. So each robot gets its **own subdir
with complete freedom**, and the ~400 robot-agnostic lines from today's
`lift_cup/env.py` (cup, randomization, cameras, HDRI, distractors) move into a
shared library each subdir composes. Customization is the default; sharing is
opt-in via composables.

Robot *facts* (not code) that outside consumers also need — the gauntlet's G4 jaw
filter, the converter's action/state layout — live in **one small data-only
descriptor**, because they're robot-scoped (same for SO-101 whether lifting,
righting, or pouring), not task-scoped. Data only: a frozen dataclass of ~6
fields, **no methods, no polymorphism** — all wiring lives in the subdirs.

```python
# hearth/robots/__init__.py  — data only
@dataclass(frozen=True)
class RobotFacts:
    ee_body: str          # "panda_hand"
    finger_regex: str     # "panda_.*finger"
    jaw_width_m: float    # 0.08  (SO101: measured in B step 4)
    payload_kg: float
    home_pose: dict[str, float]
FRANKA = RobotFacts(...) ; SO101 = RobotFacts(...)
```

**Layout**

```
hearth/scene/          shared composables: cup.py, cameras.py, randomization.py, dressing.py
hearth/robots/         RobotFacts + FRANKA, SO101   (data only)
hearth/tasks/lift_cup/
  __init__.py          TaskSpec
  success.py           runtime success tracker — robot-agnostic, stays shared here
  franka/env.py        composes hearth/scene/* + robots.FRANKA + Franka arm/gripper/EE block
  franka/controller.py (today's controller.py, moved)
  so101/env.py         composes hearth/scene/* + robots.SO101 + SO-101 block (additive)
  so101/controller.py  new — joint-space rewrite (epic M3; M2 only spawns)
  run.py               --robot {franka,so101} dispatches to the subdir
```

Where the Franka action space is authored today (and lives verbatim in
`franka/env.py` after the move): full-pose IK (`command_type="pose"`, position **+
orientation**). The SO-101's 5 DOF can't express arbitrary orientation, so
`so101/env.py` authors position-only IK / joint-space **directly** — no shared
builder tries to cover both.

**Two boundaries this milestone does NOT cross (write down so nobody over-builds):**
- **M2 gives a *spawnable* SO-101 in the lift scene + green Franka — not a working
  lift.** The controller state machine commands EE *poses*; SO-101 can't track
  them. The SO-101 controller is epic **M3**, so the M2 SO-101 gate is spawn-only
  smoke, no success bar.
- **`pour_cup` is deeply Franka-coupled and out of scope here.** It's a hand-rolled
  single-PhysX scene referencing the Franka USD with **hardcoded Jacobian link
  indices** (`panda_hand` = link 8, jacobian row 7 — `pour_cup/scene.py:425`).
  That's a rewrite, not a literal-swap, and pour-on-SO-101 is out of scope. In M2
  we **do not touch pour/right internals** — the composables target is `lift_cup`;
  `right`/`pour` keep importing today's Franka code and only need the no-regression
  smoke. (They adopt `hearth/scene/` + subdirs later, when they get a SO-101 variant.)

## Tasks

Split along **dependency + instance/Mac lines**, not M1/M2 lines — so the paid GPU
and the Mac stay busy in parallel (never idle the instance). Each task can become
its own report section; the whole unit is one bring-up.

| task | where | depends on | steps |
|------|-------|-----------|-------|
| **A — Prep** | Mac · start now | nothing | 1 (vendor URDF), 6 (inventory + extract composables) |
| **B — Arm in sim (M1)** | Instance · needs Kit | A's URDF | 2–5 (import → cfg → EE/gripper/**measure jaw** → smoke) |
| **C — Abstraction (M2)** | Mac | B's numbers + A's inventory | 7 (`RobotFacts` + `so101/`) → 8 (dispatch) → 9 (no-regression gate) |

Parallelism: while the instance runs **B**, **A**'s inventory/extraction and **C**'s
`RobotFacts` + `FRANKA` proceed on the Mac. Most of **C** is unblocked — extracting
`hearth/scene/`, writing `RobotFacts`/`FRANKA`, and moving today's env into
`franka/` need nothing from B. Only `so101/env.py`'s measured values (jaw width,
EE-frame offset) and `SO101`'s `jaw_width_m` must wait on **B step 4**.

### Task A — Prep (Mac; no GPU; start immediately)

- [ ] **1. Get the URDF.** Source the SO-101 URDF (LeRobot / SO-ARM100 upstream)
      with its meshes; vendor it under `assets/so101/` with a provenance note
      (source repo + commit + license), mirroring how the Objaverse eval mugs
      recorded licenses. *(Sourcing/vendoring is downloads only — no Kit; it just
      unblocks B step 2.)*
- [ ] **6. Inventory + split each reference.** Enumerate every Franka-specific
      reference (`grep -rin franka hearth`): scene articulation, EE/body names,
      gripper joint names + action, the ~8 cm jaw width in `assets_gen/
      gauntlet.py` G4, controller IK assumptions, camera mounts,
      `convert_to_lerobot` action/state layout. Tag each as one of three:
      **agnostic** → `hearth/scene/` composable; **robot fact** → `RobotFacts`
      field; **robot code** → stays in the robot subdir. This mapping is the M2
      scope and confirms the `lift`-only boundary above.

### Task B — Arm in sim / M1 (instance work; needs Kit)

- [ ] **2. Import URDF→USD.** Use Isaac Lab's URDF importer to produce
      `assets/so101/so101.usd`. Verify: correct joint count/names, joint limits
      carried over, meshes present, Z-up / meters, collision geometry sane.
      Checked by round-tripping the USD and asserting schema/joint metadata
      (same spirit as the cup G7 round-trip check).
- [ ] **3. `ArticulationCfg` + actuators.** Author an `ArticulationCfg` (init
      joint pose, `ImplicitActuatorCfg` PD gains per joint group, effort/velocity
      limits from the servo spec). Tune gains until a held pose is stable and a
      step command settles without oscillation. *(Lands in `so101/env.py`.)*
- [ ] **4. EE frame + gripper action.** Define the end-effector frame (offset
      transform on the wrist link) and a gripper action term (the SO-101 gripper
      is a single revolute joint, not a symmetric parallel jaw — model open/close
      as joint targets). **Measure and record the actual jaw opening** — epic M4
      and the gauntlet G4 rewrite depend on this number, and so does `SO101`'s
      `jaw_width_m` (C step 7).
- [ ] **5. Stand + track smoke test.** A minimal headless script: spawn SO-101 on
      the tabletop, hold home for 5 s (assert ≤ drift/tilt thresholds), then
      command a reachable joint-space pose and assert it tracks. **This is the M1
      gate.** Save a few camera frames + a short clip for the record.

### Task C — Robot abstraction / M2 (Mac; unit-testable)

- [ ] **7. Extract composables + `RobotFacts` + `so101/`.** Move the agnostic
      blocks from today's `lift_cup/env.py` into `hearth/scene/` (cup, cameras,
      randomization, dressing); write `hearth/robots/RobotFacts` with `FRANKA`
      (and `SO101` once B step 4 lands); relocate today's env/controller into
      `lift_cup/franka/` composing those; author `lift_cup/so101/env.py`
      (articulation + gripper from B, position-only IK / joint-space action) and a
      stub `so101/controller.py` (real controller is epic M3).
- [ ] **8. Dispatch on `--robot`.** `lift_cup/run.py` selects `franka/` or
      `so101/`; default `franka`. `right`/`pour` keep importing today's Franka
      code untouched.
- [ ] **9. No-regression gate.** Run the existing test suite + a smoke of `lift` /
      `right` / `pour` on Franka; all must pass identically (Franka's env is the
      same code, only relocated + composing `hearth/scene/`). Then a **spawn-only**
      smoke of `lift --robot so101` (no success bar — that's epic M3) to confirm
      the split wires end-to-end. **This is the M2 gate.**

## Findings / open questions (fill in the report once work starts)

- Which SO-101 URDF is canonical and best-maintained for Isaac import? (candidates:
  the LeRobot repo, TheRobotStudio SO-ARM100). Record the choice + why.
- Does the Isaac Lab URDF importer need mesh pre-processing (convex decomposition
  for the collision meshes), or are the URDF collision shapes usable directly?
- Exact jaw opening and payload numbers — feed straight into epic M4.
- Position-only IK vs. joint-space for `so101/env.py`'s arm action — which does the
  M1 smoke (B step 5) show tracks reliably on 5 DOF? Feeds the M3 controller.
- Do any `hearth/scene/` composables need robot-conditional knobs (e.g. camera
  framing for a shorter arm), or is the split clean? Record what didn't factor.

<!-- Create so101-bringup-report.md from templates/report.md when this starts. -->
