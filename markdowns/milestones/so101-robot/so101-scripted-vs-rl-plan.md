---
title: SO-101 lift dataset — scripted vs RL (two-track comparison)
status: active
owner: hearth-team
updated: 2026-07-25
parent: so101-robot-plan.md
superseded_by: 
---

# SO-101 Lift Dataset: Scripted vs RL — a head-to-head

> **Summary.** Produce the SO-101 lift-cup dataset **two ways** — from a
> hand-**scripted** expert (Track A) and from a **learned RL** policy (Track B) —
> on the *same* task, robot, cup, and env, then **compare** them (Track C). The
> question we're answering: *can RL replace hand-scripted controllers for data
> generation?* — the `alphago-sim` thesis, tested concretely on one task. We keep
> whichever produces better real-transferable data, and we learn how much each
> approach actually costs to build.

**Why this exists.** Hand-scripting every grasp detail does not scale — the M3
grind (16+ instance iterations chasing IK frames, offsets, cup size, grip) proved
it on a *single* config. RL generalizes and automates the controller *and* its
details from reward. But scripted is closer to done and gives a baseline. So: ship
the scripted dataset first, build the RL one in parallel, and compare head-to-head.

## Invariants (both tracks share these — for a fair comparison)

- **Same task/env/robot/cup:** `Hearth-Lift-Cup-SO101-v0`, the SO-101, the pinned
  canonical cup (M3), the shared scene.
- **Same data contract (D3):** both record `observation.state` + `action` as the
  **6 joint positions/targets** (LeRobot SO-101 convention → real-transferable).
- **Same audits + card format:** both run the two-stage audit pipeline and get a
  dataset card, so quality is measured identically.
- **Same success definition:** cup lifted ≥ 0.08 m from rest (`SuccessTracker`).

## Track A — Scripted expert → `hearth-lift-cup-so101-scripted`

Finishes the current M3 work, then generates.

- [ ] **A1. First lift.** Apply the `body_offset` fix (put the jaw-opening center on
      the cup, exactly as the Franka's `body_offset=[0,0,0.107]` does) → cup lifts.
      *(so101-lift-controller-report.md has the diagnosis.)*
- [ ] **A2. `SO101LiftController`.** Scripted state machine (HOME→…→HOLD), closed-loop
      descend to null IK undershoot; `compute()` returns the joint/action vector.
- [ ] **A3. Wire `run.py --robot so101`** off `--smoke`; record joint-space (D3).
- [ ] **A4. Success rate.** Tune to a workable rate at the canonical config
      (target ≥60%, M3 gate); note the rate honestly if below.
- [ ] **A5. Generate + audit + card.** Batch a few hundred episodes; run audits;
      write the card. Deliverable: a reviewable dataset.

## Track B — learned/automated policy → `hearth-lift-cup-so101-rl`

Two candidate approaches to automating the expert (both kill the hand-scripting
problem; they differ in *how*). **B-RL is primary; B-cuRobo is the fallback /
second comparator** if RL stalls on reward shaping — or, budget permitting, run
both and add a third column to the comparison.

### B-RL (primary): joint-space PPO on the env's existing rewards

The env is *already* an Isaac Lab RL environment: `LiftEnvCfg` (`ManagerBasedRLEnvCfg`)
ships the grasp-lift reward (`reaching_object`, `lifting_object` w=15,
`object_goal_tracking`, smoothness penalties) and Isaac Lab has `rsl_rl`/`rl_games`/
`skrl` installed. We've been ignoring the reward and scripting instead — Track B
turns it on. The policy *learns* the controller and all its details from reward.

- [ ] **B1. Joint-space RL action.** Give the SO-101 a joint-space action variant
      (policy outputs the 6 joint targets — no IK, no frame/offset headaches; the
      policy learns the grasp geometry itself). Register `...-SO101-RL-v0`.
- [ ] **B2. Reward + obs review.** Sanity-check the inherited lift rewards for the
      SO-101 (heights/thresholds), define the privileged **teacher** obs (cup pose +
      proprio). Pick `rsl_rl` PPO + a config.
- [ ] **B3. Train.** Thousands of parallel envs on the A10; train to convergence;
      log the learned success rate. (Uncertain — a weak/failed policy is itself a
      valid comparison result.)
- [ ] **B4. Generate dataset.** Roll the policy out (with the same randomization) →
      record joint-space episodes (D3) → audits + card. *(Optional stretch: distill
      to a vision student for the real deployment path — teacher→student.)*

### B-cuRobo (alternative): GPU motion-planned expert, no learning

[cuRobo](https://curobo.org) (NVIDIA) is a GPU-accelerated motion-generation
library: give it the robot's URDF + the grasp pose, and it plans collision-free,
smooth, jerk-optimized joint trajectories — **automating the controller without
either scripting *or* training**. No reward shaping, deterministic, and its
trajectories are typically smoother/servo-friendlier than both scripted and raw-RL.
Cost: a new dependency (install into the `hearth` env), and it still needs a grasp
*pose* chosen (from the cup pose — simple for a cylindrical cup).

- [ ] **Bc1. Install + load the SO-101 URDF** into cuRobo; verify FK matches sim.
- [ ] **Bc2. Plan pick trajectories** (pre-grasp → grasp → lift) to the canonical
      cup; execute in sim via joint-position actions; measure success.
- [ ] **Bc3. Generate dataset** the same way as B4 (joint-space D3, audits, card).

**When to use which:** try B-RL first (it's the alphago-sim thesis and needs no new
deps). Fall back to — or additionally run — B-cuRobo if PPO won't converge within
budget, or to get a third data point: *scripted vs learned vs planned*.

## Track C — Compare (the actual deliverable)

Same eval harness + dataset format for both. Report a table across:

| dimension | how measured |
|-----------|--------------|
| **Success rate** | % lifted, canonical config **and** randomized cup poses (generalization) |
| **Trajectory quality** | joint smoothness / jerk; within servo velocity+effort limits (servo-plausibility → real transfer) |
| **Data diversity** | spread of trajectories/approaches (scripted = few styles; RL = ?) |
| **Generalization** | success on held-out cup poses not seen while tuning/training |
| **Cost to build** | human effort (scripting+tuning vs reward-shaping+training) + GPU \$ + wall-clock |
| **Sim-to-real readiness** | qualitative: which data looks smoother / more physically plausible / more deployable |

- [ ] **C1. Common eval harness** — run both experts over the same episode set +
      randomized poses; compute the table.
- [ ] **C2. Comparison report** — `so101-scripted-vs-rl-report.md`: the table, the
      two dataset cards side by side, and a recommendation (which to ship, and the
      verdict on "can RL replace scripting here?").

## Sequencing & honest expectations

- **Track A first** (closest to done: 1 fix from a lift). Ship a reviewable dataset.
- **Track B in parallel/after** — bigger, uncertain effort (reward shaping + training
  + eval). It may not beat scripted on the first pass; that's a legitimate finding.
- Interleave GPU work; never idle the instance; terminate between phases.
- This is the concrete, one-task pilot of the `alphago-sim` epic. If RL wins (or
  ties with far less human effort), it justifies scaling learned generation to the
  whole task catalog.

## Findings / open questions (fill in the reports as work lands)

- Does joint-space PPO actually learn a SO-101 lift on the inherited lift rewards,
  or does the small gripper / 5-DOF need reward shaping? How long to train?
- Is RL data *more* or *less* diverse than scripted for the same task? (affects the
  downstream policy's robustness)
- Cost crossover: at what point does reward-shaping+training beat per-config scripting?
