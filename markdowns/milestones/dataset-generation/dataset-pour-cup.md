---
title: hearth-pour-cup-v03
status: shipped
updated: 2026-07-23
---

# `hearth-pour-cup-v03` — dataset card (VERIFICATION SCALE)

**Read this first.** Small verification set. v03 supersedes v02 and adds **handled
cups** via a new reorient stage (v02 was handleless-only; v0 predates the side
grasp, realism, the physics fix and the spill fix — do not use either). Cup
pose/scale are still fixed (the pour saturates the wrist off the tuned geometry —
see limitation 1); everything else is randomized.

## What it is

A Franka Panda grasps a liquid-filled cup from a kitchen counter and pours it
into a second cup. Handled cups first go through a **reorient** stage (grasp
top-down, twist the handle to the clear side, set down) so the handle does not
foul the side grasp or the pour. Liquid is a real PhysX PBD particle fluid — not
a proxy — simulated in the same scene as the robot with two-way coupling.

| | |
|---|---|
| Task id | `pour_cup` |
| Robot | Franka Panda, IK-Abs control (`DifferentialIKController`, dls) |
| Cameras | `front` (fixed table view), `wrist` (on `panda_hand`), 256×256 RGB |
| Rate | 30 fps (control 60 Hz; every 2nd step recorded) |
| State / action | 16-d (9 joint pos + 3 EE pos + 4 EE quat) / 8-d (EE pose + gripper) |
| Cups | procedural registry, **handled + handleless**, 40-cup pool |
| **Shipped size** | **24 episodes (12 handled + 12 handleless) / 20,400 frames / 135 MB** |
| Location | `/lambda/nfs/hearth/datasets/hearth-pour-cup-v03` (NFS) |
| Final audit | **24/24 OK, 0 warn, 0 reject (0.0%)** — max EE step 0.041 m (the smooth reorient→pour home is alignment-clean, no teleport), 0 dropped at conversion |
| Success video | `media/reorient/reorient-pour-cup0005.mp4` (handled cup, 97.5% transfer) |

### Randomization (what varies per episode)

**Varied:** source & target cup identity (target constrained ≥ source top radius —
a narrow target misses regardless of the source), source cup **yaw** (which sets
the handle position and so exercises the reorient), kitchen HDRI dome, PBR
floor/table (+tablecloth), per-episode key light, cup colours, 2–4 visual-only
props, `fill_frac`, fluid colour (8 drinks), dataset-camera jitter, cup mass
(0.25–0.40 kg), contact friction. **Fixed:** cup spawn pose, separation & pour
axis, cup scale (0.65).

## Three stages, labelled separately

* `reorient` (handled cups only, when the handle is not already clear) — grasp
  top-down, twist the cup so the handle points to the far side of the side grasp,
  set down, release. The arm then smoothly returns to the pour rest pose.
* `lift` — cup raised ≥8 cm and still held.
* `pour` — ≥60% transferred to the target AND ≤2% spill delta, post-retreat.

**Rates over the 24 shipped episodes:**

| | lift | poured ≥60% transfer | clean pour (≤2% spill) |
|---|---|---|---|
| all (24) | **24/24** | **11/24 (46%)** | 7/24 (29%) |
| handleless (12) | 12/12 | **9/12 (75%)** | — |
| handled (12) | 12/12 | **2/12 (17%)** | — |

**Handled cups now pour (0% → some) — but at a much lower pool rate than
handleless.** The reorient is proven to work: on the 8-cup gate handled cup_0005
poured 97%, cup_0008 88%, and the success video is a handled cup at 97.5%. But in
the random-yaw pool the rate falls to ~17% (see limitation 2).

## Known limitations — please read

1. **Cup GEOMETRY (pose/scale) is fixed.** Randomizing it flips the pour's IK
   branch — joint6 saturates against its ~215° limit, the tilt stops below the
   ~110° cliff and the liquid misses (session 8). So the set generalizes over
   appearance/fill/fluid/camera/mass/friction/cup-identity/handle-position, NOT
   over where the cup is or how big it is. The unlock is robust tilt/redundancy
   control (keep the tilt a joint7 roll across geometries).
2. **Handled cups pour at only ~17% in the pool.** Two causes: (a) the reorient
   twists the handle to the far side of the grasp (-x), but a handle starting near
   the near side needs a ~180° twist that joint7 cannot complete, so it lands
   short and still fouls; (b) the handle mass makes the tilt harder for some
   geometries. The clear next step is to target the NEAREST edge of the clear zone
   (≈±45° around -x) rather than dead-centre, capping the twist at ~135°, plus the
   robust-tilt work in (1). The reorient itself is correct — see the video.
3. **Strict spill labelling.** `pour` requires ≤2% spill delta over a per-episode
   pre-pour baseline; many completed pours (high transfer) are labelled `spilled`.
   `spilled`/`missed_target` are also the most solver-sensitive labels.
4. **Solver settings are part of the task definition** (`substeps=4`,
   `solver_position_iterations=16`, `particle_contact_offset=3 mm` pinned).
5. **Verification scale.** 24 episodes, not thousands.

## What changed from v02

* **Handled cups included** via the reorient stage (v02 was handleless-only,
  excluding ~58% of the registry).
* **Target-width constraint** — the target is now always ≥ the source's top radius
  (a narrow target read as 0% for any source in an 8-cup gate).
* Smooth joint-space home between reorient and pour keeps recorded frames
  alignment-clean (no teleport).

## Generation

`run_pour_batch.py --fixed_geometry` (all cups) → `run_pour.py --record` → npz →
`merge_intermediates.py` → `convert_parallel.py` (LeRobot v3) → `audit_dataset.py`.
**2 workers** (4–5 starve the renderer). Handled sources get 2000 steps (reorient
+ pour), handleless 1400.

## Architecture note

The pour scene does NOT use a `ManagerBasedEnv` (a `SimulationContext` freezes the
PBD solver, IsaacLab #2004). Built and stepped via `omni.physx`;
`omni.physics.tensors` gives DOF state + Jacobians; `DifferentialIKController` is
reused as pure math. No event manager — every randomization axis is applied by
hand in `pour_scene.py` / `run_pour.py`.
