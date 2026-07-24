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

### The remaining gap (step 2 blocker)
Best attempt (wf=1.0, target 2 cm below cup center): gripper straight down,
**reach_err ~2.4 cm — but a systematic ~2 cm FORWARD (x) offset** puts the jaws
just in front of the cup, knocking it (cup ends at z=0) instead of bracketing it.
Likely the `gripper_frame_link` frame → actual jaw-tip vector has an x-component
when the gripper is pitched, and/or DLS damping undershoot. **Not yet a lift.**

## Next steps

1. **Close the 2 cm gap (finish step 2).** Compensate the forward-x offset
   (target x back ~2 cm, or model the `gripper_frame_link`→jaw-tip vector at the
   grasp wrist angle); confirm the jaws bracket the cup body and a close+lift raises
   it. Iterate wrist_flex / grasp-z / grip force. *This is where a lift first happens.*
2. **Build `SO101LiftController`** (step 3) once a hand-scripted grasp lifts:
   same state machine as Franka, `compute()` returns `[ee_pos(3), gripper,
   wrist_flex, wrist_roll]` in the **alphabetical** action order above.
3. Wire `run.py --robot so101` off `--smoke`; record joint-space state/action (D3).
4. Tune to ≥60% (M3 gate).

**Instance cost this session:** M3 probe A10 ~1 h ≈ ~$1.3 (reach probe + 4 grasp
iterations). Two prior sessions (bring-up, M2 gate) ≈ ~$1.6. Running epic total ≈ ~$2.9.
