# STATUS — project dashboard

**Read order:** this file → the active task's report (linked under **Now**) → that
task's plan if you need the intent. Per-task detail lives in each report's
**Current state / Next steps / Findings**. There is no global notes or history —
durable learnings live in the relevant report's **Findings**.

_Updated 2026-07-24._

## Epics (in `milestones/`)

### `initialization/` — the 6-week sprint · **done**
Built the pipeline end-to-end: custom cup scene → domain randomization → LeRobot-v3
data → 5k-scale generation → episode viewer. Tags v0.1–v0.4. Weeks 1–5 all shipped.

### `dataset-generation/` — quality + the task catalog · **active**
| subtask | status | one-line |
|---------|--------|----------|
| quality-and-audits | done | two-stage audits + offline outcome classifier |
| cup-registry-and-righting | done | 300-cup registry + `hearth-right-cup-5k` shipped |
| **pouring** | **active** | pour with real fluid; `hearth-pour-cup-v03` shipped — **current focus** |

### `so101-robot/` — second supported arm + first SO-101 dataset · **active**
Add the SO-101 low-cost arm alongside the Franka (shared `hearth/scene/` composables +
per-robot task subdirs + data-only `RobotFacts`; Franka unaffected) and ship one
SO-101-native LeRobot dataset. **Bring-up (M1+M2) done + verified** on branch
`so101-bringup` ([report](milestones/so101-robot/so101-bringup-report.md)): SO-101
imported & spawns stably; Franka no-regression proven byte-identical (seed-parity).
Branch is mergeable. **Next = epic M3** (SO-101 lift controller — note SO-101 reach
vs. cup placement), then M4 gauntlet / M5 dataset.

### `training/` — **deferred** (no owner assigned)
### `infrastructure/` — **draft** (backlog)

### `alphago-sim/` — **draft** (not started) — AlphaGo-style search (learned value/policy + MCTS-family, self-improving from sim reward) as a task-agnostic replacement for scripted-controller data generation; M1 target is right-cup vs. its 57.6% scripted baseline.

## Now

- **Active task:** SO-101 scripted-vs-RL datasets → [`milestones/so101-robot/so101-scripted-vs-rl-plan.md`](milestones/so101-robot/so101-scripted-vs-rl-plan.md)
  (branch **`so101-bringup`** — work there, not main). Read
  [`so101-lift-controller-report.md`](milestones/so101-robot/so101-lift-controller-report.md)
  for the exact resume point.
- **Next action:** Track A step A1 — apply the measured jaw-center `body_offset` to
  the SO-101 IK action (the probe in `hearth/scripts/so101/grasp_probe.py` prints
  `BODY_OFFSET_LOCAL` at the grasp pose; set it as `body_offset.pos` in
  `so101/env.py`, re-run probe → expect first lift). Then A2–A5 (controller →
  run.py → rate → dataset), then Track B (RL primary, cuRobo alternative), then the
  Track C comparison.
- **Paused (resume after SO-101):** pouring → [`milestones/dataset-generation/pouring-report.md`](milestones/dataset-generation/pouring-report.md)
  — next was clear-zone-edge targeting + robust-tilt.

## Key facts a new session needs

- Local machine = Mac (no NVIDIA GPU): coding, docs, git, viewing videos/stream. All sim runs on the cloud A10.
- SSH: `ssh ubuntu@<instance-ip>` (key `~/.ssh/id_ed25519`; new IP each instance).
- **Fresh-instance restore** (~15 min): follow [`reference/environment.md`](reference/environment.md) — apt driver + reboot + graphics libs, rsync caches back from `/lambda/nfs/hearth/instance-state/`, conda env is on NFS. Attach the `hearth` filesystem at launch (same region!).
- **Two conda envs** (their pins conflict): `hearth` (Isaac Sim + Isaac Lab, all sim) and `lerobot` (numpy 2 + lerobot 0.4.4, dataset conversion).
- Ops: run everything in tmux; **terminate the instance every time you step away** (~$1.29/h idle); the driver version varies per image (detect it — see environment.md).

---

## Conventions (non-negotiable)

- Every sim script accepts `--headless` and `--num_envs`.
- Tunables live in config dataclasses, not inline constants.
- Randomization goes through Isaac Lab's event manager, never hand-rolled.
- The maintainer commits personally; update the active report + this dashboard before ending a session.
