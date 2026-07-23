---
title: AlphaGo-style search for dataset generation
status: draft
owner: Nadia
updated: 2026-07-23
parent: 
superseded_by: 
---

# AlphaGo-style search for dataset generation

> **Summary.** Every hearth task today needs a hand-scripted expert controller
> before we can record a single demonstration — someone writes the grasp/tilt/
> rotate state machine by hand, per task. This epic asks whether an
> **AlphaGo-style method** (a learned value/policy network combined with
> search, MCTS-family, self-improving purely from reward in simulation) can
> **discover successful task trajectories on its own**, and do it in a way
> that generalizes across tasks rather than being re-derived per task. Isaac
> Sim plays the role of AlphaGo's perfect game model, and the task success
> classifiers we already ship (righting, lift, pour) play the role of the win
> signal. If it works, the payoff is a task-agnostic data-generation engine —
> feed it a reward function, get demonstrations back — instead of an
> engineer scripting a new controller for every task. That is also the
> substrate the roadmap's prompt-to-data ambition (C1 in
> [`../../reference/roadmap.md`](../../reference/roadmap.md)) eventually needs:
> "describe a task, get data" only works if trajectories can be found without
> a human writing the controller. This is a research bet, not a committed
> deliverable: prove it on the simplest task first, and only scale up if each
> gate passes.

## Requirements

What must be true for this to be "done" — scope, constraints, and the gates
(explicit pass/fail criteria) for each milestone. Each milestone is gated on
the one before it; do not start M2 compute until M1's gate is met.

| # | milestone | gate (pass/fail) | status |
|---|-----------|------------------|--------|
| 1 | **RL-trainable right-cup env + baseline optimizer** — wrap right-cup as an RL env (reward from the success latch + shaped tilt signal, RL-style termination, vectorized rollouts) and get a model-free baseline (PPO via Isaac Lab's native `rsl_rl`) to converge | PPO policy reaches **≥57.6% success** (the scripted expert's shipped rate on `hearth-right-cup-5k`) on held-out randomization seeds, from reward alone — no demonstrations | ⬜ |
| 2 | **Search + learned value** — add a learned value network and MCTS-family search over a tractable action space (waypoint/primitive-level, not raw joint torques) | Search-guided policy beats the M1 PPO baseline's success rate on right-cup | ⬜ |
| 3 | **Emit discovered trajectories as a LeRobot dataset** — convert successful searched rollouts through the existing LeRobot v3 pipeline | An audited dataset generated with **zero scripted-controller code** | ⬜ |
| 4 | **Generalization** — port the same method (no new task-specific controller engineering) to a second task (lift-cup is the easier port, pour-cup the harder one) | The method reaches useful success on a second task with only a reward-function change, no bespoke expert | ⬜ |

**Why right-cup first (maintainer's decision).** It is the hardest task we
have that is still pure rigid-body physics (no fluids), it already has a
graduated reward signal (dense per-step tilt-from-vertical, not just a sparse
win/lose), and it has an honest, already-measured baseline to beat: the
scripted expert ships **57.6% success** overall (handleless 80% / handled
41%) in `hearth-right-cup-5k`
([`../dataset-generation/dataset-right-cup.md`](../dataset-generation/dataset-right-cup.md)).
Beating a documented number, rather than "looking plausible," is the gate.

**Concrete substrate this reuses (read before building):**
- Env / task code: `hearth/tasks/right_cup/env.py`, `controller.py` (the
  scripted expert this epic tries to replace, not just beat), `success.py`,
  `run.py`.
- Reward source: `RightingSuccessCfg` in `success.py` — upright within 10°
  tilt, base on the table, stable for ≥60 consecutive steps, gripper
  retreated ≥10 cm. This is the sparse "win" signal.
- Dense shaping signal: the per-step cup tilt-from-vertical is already
  recoverable from the recorded cup quaternion — see `classify_righting_episode`
  in `hearth/data/outcome.py` and the righting failure taxonomy there
  (rolled_away, slip, placed_but_toppled). Use it for reward shaping in M1,
  not as a replacement for the sparse success gate.

**Out of scope for this epic (write down so nobody builds it early):**
- Real-hardware transfer of any discovered policy (this epic is sim-only).
- Model-based world-model learning (a "learned Isaac Sim") — we use the real
  simulator as the model, the way AlphaGo used the real game rules, not a
  learned dynamics model. Note it as a future direction only.
- Multi-task / meta-learned single policy across tasks — M4 is *porting* the
  method per task, not a single policy that already generalizes zero-shot.

## Steps

Ordered execution checklist derived from the milestones above; each item
states how it's verified. Read in order — the risk is deliberately
front-loaded low and back-loaded high: M1 is plumbing-heavy but low
research-risk (it's "does PPO converge," a solved problem), M2 is the real
research risk (continuous-action MCTS-family search is an open design
question, not a known recipe), and M4 is the thesis payoff (generalization,
not just one task solved).

- [ ] **1. Build the RL wrapper around right-cup.** Today's `env.py`/`run.py`
      is a demo-*recording* env driven by the scripted controller — it has no
      RL-shaped reward, termination, or vectorized reset loop. Add those
      (reward = sparse success latch + dense tilt-shaping term, termination on
      success/timeout/cup-off-table, batched resets across `num_envs`). Verified
      by: env passes a random-action smoke test (steps without NaNs/crashes for
      N episodes across `num_envs` parallel envs).
- [ ] **2. Train the PPO baseline.** Wire up Isaac Lab's native `rsl_rl` PPO
      against the wrapped env. Verified by: learning curve trending upward and
      a final held-out-seed success rate reported; gate is ≥57.6%.
- [ ] **3. Pick and justify the search action space.** Continuous-action
      MCTS is not a settled recipe — decide between waypoint/primitive-level
      discretized actions (simpler, likely first choice) vs. continuous-action
      search variants (Sampled MuZero, progressive widening) before writing
      any search code. Verified by: a written design note (in the report,
      once work starts) naming the choice and why.
- [ ] **4. Train the value network + search loop.** Self-play-style
      improvement: rollouts guided by search, value net trained on outcomes,
      repeat. Verified by: search-guided success rate on right-cup exceeds the
      M1 PPO number on the same held-out seeds.
- [ ] **5. Convert discovered rollouts to a LeRobot dataset.** Route
      successful search-generated episodes through the existing
      `hearth/data/convert_to_lerobot.py` / audit pipeline, unmodified where
      possible. Verified by: two-stage audits pass, dataset card written,
      **zero scripted-controller code** in the generation path for this
      dataset (documented explicitly on the card).
- [ ] **6. Port to a second task.** Apply the same env-wrapping + search
      recipe to lift-cup (try this first — easiest) or pour-cup (hardest;
      attempt only after lift-cup works) using only a new reward function, no
      new bespoke controller. Verified by: a useful (non-trivial, reported)
      success rate on the second task, with a note on what, if anything, had
      to change beyond the reward.

**Compute and cost note.** This epic is compute-bound and needs the cloud A10
GPU for every milestone past the design stage — there is no meaningful
Mac-only progress once M1 training starts. Model-free RL and on-policy
search both require **far more simulated steps than demo recording**:
recording one scripted episode costs one rollout, but PPO/MCTS training
needs millions of environment steps to converge even on a task this small.
Budget accordingly before committing instance time, and treat this as the
standing "spare instance time" candidate only after checking it doesn't
starve the active dataset-generation work (per `CLAUDE.md`'s instance-utilization
rule) — do not let this epic idle-burn the GPU if a shipping-dataset gate is
also waiting on it.

<!-- When work starts, create alphago-sim-plan's first milestone as its own
     <name>-report.md from templates/report.md for the living state. -->
