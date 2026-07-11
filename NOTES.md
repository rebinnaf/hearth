# Running Log

Decisions, links, learnings, and cloud spend tracking. Newest entries at the top.

## Cloud spend log

| Date | Provider | Instance | Hours | Cost | Notes |
|------|----------|----------|-------|------|-------|
| 2026-07-02/03 | Lambda | A10 24GB @ $0.75/hr | ~10 | ~$7.50 | Day 1 install+verify; incl. overnight idle — terminate promptly next time! |
| 2026-07-03 | Lambda | A10 24GB @ $0.75/hr | ~2.5 | ~$2 | GUI livestream session: watched shipped lift-cube state machine run live; WebRTC recipe documented |

## Log

### 2026-07-11 — Day 2 ✅ COMPLETE (study day, instance off, $0)

Studied USD basics, Isaac Lab architecture, FK/IK, LeRobot format; verified via Q&A. Big-picture understanding confirmed; syntax will be cribbed from the lift task on Days 3–4 (by design).

**(a) USD glossary**
- **Stage** — the fully composed scene, assembled at load time from layers.
- **Prim** — a node in the scene tree (Xform, Mesh, Light, …); our cup = a small subtree of prims.
- **Layer** — a file contributing "opinions" about prims; stronger layers override weaker ones non-destructively.
- **Reference** — a prim that points at an external .usd instead of copying it; local overrides (pose, scale) sit on top. Enables multi-env cloning + week-2 randomization without touching asset files.
- **Xform** — a transform prim; positions/rotates/scales everything beneath it.

**(b) ManagerBased pipeline** (one step): policy — for us the Day-4 scripted state machine, *outside* the env — emits an action → **ActionManager** translates it to joint targets (IK-Abs term / `DifferentialIKController`) → physics steps → **ObservationManager** builds next obs → **TerminationManager** checks episode end. On reset only: **EventManager** fires randomization terms (modes: `startup`/`reset`/`interval`) — this is where ALL domain randomization lives (week 2's core tool; declarative config, vectorized, reproducible). **Scene** cfg declares what exists (robot/table/cup/cameras). RewardManager ignored — we script the expert, no RL.

**(c) Action space chosen: IK-Abs**, mirroring `lift_cube_sm.py`. 8-dim action = EE position (3) + orientation quaternion (4) + gripper (1). Differential IK converges *locally* → keep targets near current pose; the state machine's staged targets (PRE_GRASP → DESCEND → …) are exactly that mechanism. FK answers "has the hand arrived?" for state transitions.

**(d) LeRobot features sketch** (per timestep): `observation.images.cam_1` / `cam_2` (RGB, stored as video; + depth), `observation.state` (joint pos + gripper), `action` (the 8-dim command = training label), timestamps/indices. Per episode: success flag (from `success.py`) + our randomization params (differentiator: reproducible episodes, failure analysis by condition).
- Key insight 1: the **action stream** is what makes it a training set, not a video collection.
- Key insight 2: privileged cup pose is read by the *expert* only and never stored in observations → dataset stays non-privileged; policy must find the cup in pixels. Standard scripted-expert recipe.

### 2026-07-03 — Day 1 ✅ COMPLETE
- **Day 1 exit criterion met**: 1280×720 MP4 of Franka lift-cube task rendered headless, synced to local. `hearth/scripts/record_video.py` is the first working repo code.
- Full stack verified on Lambda A10: Isaac Sim 5.1.0 + Isaac Lab v2.3.2 (pinned), conda env on persistent NFS (`/lambda/nfs/hearth`).
- Three real install bugs fixed & documented in environment.md:
  1. conda ToS gate (new in 2026 Anaconda)
  2. `flatdict` build failure under setuptools≥81 → core isaaclab silently missing
  3. **missing OpenGL libs (libGLU & co.) on barebones Ubuntu → renderer SIGKILL** — the big one, cost ~2 hrs to diagnose
- Platform decision re-validated in simulator-comparison.md: stay Isaac; fallback ladder now ManiSkill3 → Genesis; watch Newton + RoboCasa365.
- Ops learnings: `timeout` on isaaclab.sh leaks the python child (kill by name); tmux for everything; shader caches stashed to NFS (`instance-state/`, 662 MB) for fast restore on fresh instances.
- RunPod payment failed (card declined); on Lambda A10 for now, revisit RunPod A6000 ($0.49/hr) before week-4 bulk runs.

### Next (Day 3 — custom scene: cup on table, instance ON)
- Launch A10 + attach `hearth` fs → restore per environment.md (~15 min).
- Copy `Isaac-Lift-Cube-Franka-v0` task (`IsaacLab/source/isaaclab_tasks/.../manipulation/lift/`) into `hearth/tasks/lift_cup/` as `Hearth-Lift-Cup-v0`; cup asset w/ convex decomposition; stable-cup scene (details in STATUS.md Day 3).

### 2026-07-02 — Day 0
- Repo scaffolded per week-1 spec §2.
- Local machine: macOS (no NVIDIA GPU) → all sim work runs on a cloud RTX instance; local is for coding (Remote-SSH), notes, viewing streamed output.
- Project named `hearth`, git repo created locally.
- TODO: create cloud GPU account (RunPod or Lambda), create private GitHub remote, push.
