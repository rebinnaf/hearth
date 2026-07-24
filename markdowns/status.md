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

### `so101-robot/` — second supported arm + first SO-101 dataset · **active (bring-up)**
Add the SO-101 low-cost arm alongside the Franka (shared `hearth/scene/` composables +
per-robot task subdirs + data-only `RobotFacts`; Franka unaffected) and ship one
SO-101-native LeRobot dataset. Bring-up (M1+M2) on branch `so101-bringup`
([report](milestones/so101-robot/so101-bringup-report.md)): **M1 done** (URDF→USD
imported, SO-101 spawns & holds stable), **M2 code done + assembly-parity verified**;
one gate left = Franka lift/right/pour **success-rate** no-regression (structural
parity already proven). Then M3 controller / M4 gauntlet / M5 dataset.

### `training/` — **deferred** (no owner assigned)
### `infrastructure/` — **draft** (backlog)

### `alphago-sim/` — **draft** (not started) — AlphaGo-style search (learned value/policy + MCTS-family, self-improving from sim reward) as a task-agnostic replacement for scripted-controller data generation; M1 target is right-cup vs. its 57.6% scripted baseline.

## Now

- **Active task:** pouring → [`milestones/dataset-generation/pouring-report.md`](milestones/dataset-generation/pouring-report.md)
- **Next action:** target the nearest clear-zone edge (caps the reorient twist
  ~135°, lifting the handled-cup pool rate) + robust-tilt work; that would also
  raise the handleless rate and re-enable geometry randomization.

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
