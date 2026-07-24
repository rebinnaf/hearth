---
title: SO-101 lift controller (M3) — report
status: in-progress
updated: 2026-07-24
plan: so101-lift-controller-plan.md
---

# SO-101 lift controller (M3) — report

> Living state of M3. Plan (intent + decisions D1/D2/D3) is `so101-lift-controller-plan.md`.

## Current state

Branch `so101-bringup`. **Step 1 done, step 2 in progress** (re-split validated;
grasp not yet lifting — a well-characterized ~2 cm gap remains). All on-instance
probes done; instance terminated.

| step | state | evidence |
|------|-------|----------|
| 1. edge-mount + reach/orientation probe | ✅ done | reach probe below; cup pinned at env (0.28,0,rest) |
| 2. action re-split + grasp validation | 🟡 WIP | re-split composes (act_dim=6); wrist points down; reaches ~2 cm; **not lifting yet** |
| 3. `SO101LiftController` | ⬜ | — |
| 4. wire run.py + joint logging | ⬜ | — |
| 5. tune to ≥60% | ⬜ | — |

## Findings / decisions

### Reach (D1) — solved
`reach_probe.py` from the edge-mount base `(0.12, 0, 0.05)` (env-local):
- **IK command frame is base-relative** (median reach err 7 mm vs 126 mm env-local);
  base axes are world-aligned, so `env_pos ≈ base + command`.
- **Large reachable workspace:** 87/90 swept targets < 1 cm error — env-local
  x≈0.22–0.47, y±0.15, z 0.06–0.20. Reach is not the constraint.
- **Cup pinned** at env `(0.28, 0, rest)` in `so101/env.py` (M3 = single config;
  cup_scale randomization dropped; M5 re-adds variation).
- Natural 5-DOF-IK orientation is a forward-down diagonal coupled to position
  (more-down when close/low) — confirmed explicit wrist control is needed (D2).

### Action space (D2) — re-split works; two gotchas found
Re-split to differential IK on `[shoulder_pan, shoulder_lift, elbow_flex]` +
`JointPositionAction` on `[wrist_flex, wrist_roll]` + gripper. `grasp_probe.py`:
- **`act_dim=6`, composes fine.** ⚠️ **The ActionManager orders terms
  ALPHABETICALLY**, not by definition order: the action vector is
  `[ik_pos(0:3), gripper(3), wrist_flex(4), wrist_roll(5)]` (arm, gripper, wrist).
  The controller (step 3) must emit in this order.
- **Wrist control works:** `wrist_flex≈1.0` points the gripper **straight down**
  (`grip_z=[-0.19,0,-0.98]`) and, crucially, unloads the shoulder so the arm
  reaches down to the cup (a horizontal wrist maxed `shoulder_lift` and stalled at
  z=0.22 — the reach-coupling the plan flagged).

### Step 2 — extensive grasp iteration (~16 on-instance attempts); still not lifting
Chased the grasp through several real issues (each fix baked into `so101/env.py`):

1. **D2 re-split abandoned.** IK-on-3-proximal + fixed wrist *floored the low reach*
   at z≈0.07 (a locked wrist can't help the arm reach down) — couldn't get to the
   cup. **Reverted to 5-joint position IK** (reaches precisely; natural orientation
   ~down). Data stays joint-space (D3) and it generalizes, so this is fine.
2. **Base was too high.** The `0.05` raise set the arm's low-reach floor ~1:1 →
   lowered the clamp to **table height `(0.12,0,0.0)`**.
3. **Wrong EE target (the big one).** `gripper_frame_link` — which I'd used for the
   IK and EE frame since bring-up — is a **TCP frame ~10 cm *beyond* the gripper**,
   not between the fingers. So every attempt placed a phantom point at the cup while
   the real jaws sat 8 cm away. **Retargeted IK + ee_frame to `gripper_link`** (the
   jaw base). Jaws now reach cup height.
4. **Cup too wide** for the ~3 cm jaw → **scaled the cup 0.35** (2.9 cm wide). Firmer
   grip (stiffness 60, full close −0.17).

**Where it stands:** the jaws now reach the cup and *nudge* it (cup stays on the
table at z≈0.014 instead of being launched) — but a residual **~3.5 cm forward (x)
jaw offset** means they close just in front of the cup. Naive x-compensation made
IK reach *worse* (targets pulled toward the base are harder to hit). **No lift yet.**
Video of the closest attempt saved (`so101_grasp_fail.mp4`).

**Diagnosis / clear next step:** the fix is a proper **grasp-point `body_offset`** on
the IK action — measure the jaw-opening center relative to `gripper_link` (from the
`gripper_link`/`moving_jaw` body positions the probe already dumps) and set that as
the IK `body_offset.pos`, so commanding the cup pose puts the *jaw center* on the cup
(not `gripper_link`, which is ~3.5 cm behind the opening). Then the closed-loop
descend nets a lift. This is a calibration, not a mystery — but it wants eyes on the
video + a measured offset, so I stopped here rather than burn more instance time
blind.

## Next steps

1. **Calibrate the grasp `body_offset` (finishes step 2 → first lift).** From a
   probe run, read `gripper_link` and `moving_jaw` body positions at the grasp pose,
   compute the jaw-opening center in `gripper_link`'s local frame, set it as the IK
   action `body_offset.pos`. Re-run the grasp probe — expect a lift. Watch the video
   to confirm the jaws bracket the cup.
2. **Build `SO101LiftController`** (step 3): same state machine as Franka;
   closed-loop descend (re-command target+residual) to null IK undershoot;
   `compute()` returns `[ee_pos(3), gripper]` (act_dim=4; the 5-joint-IK revision
   dropped the explicit wrist).
3. Wire `run.py --robot so101` off `--smoke`; record joint-space state/action (D3).
4. Tune to ≥60% (M3 gate) → then M5-lite dataset.

**Config now in `so101/env.py`:** base `(0.12,0,0)`, cup pinned `(0.28,0,·)` scaled
`0.35`, 5-joint IK on `gripper_link`, grip stiffness 60 / close −0.17.

**Instance cost:** this session (M3 grasp, ~16 iterations) ~$2. Prior: bring-up +
M2-gate + M3-probe ≈ ~$2.9. **Running epic total ≈ ~$4.9.**
