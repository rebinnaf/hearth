# Running Log

Decisions, links, learnings, and cloud spend tracking. Newest entries at the top.

## Cloud spend log

| Date | Provider | Instance | Hours | Cost | Notes |
|------|----------|----------|-------|------|-------|
| 2026-07-02/03 | Lambda | A10 24GB @ $0.75/hr | ~10 | ~$7.50 | Day 1 install+verify; incl. overnight idle — terminate promptly next time! |
| 2026-07-03 | Lambda | A10 24GB @ $0.75/hr | ~2.5 | ~$2 | GUI livestream session: watched shipped lift-cube state machine run live; WebRTC recipe documented |

## Log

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

### Next (Day 2 — study day, instance can be TERMINATED, costs nothing)
- USD basics, Isaac Lab architecture (ManagerBased envs, event manager), manipulation minimum, LeRobot format skim → notes here.
- Day 3 entry point: copy `Isaac-Lift-Cube-Franka-v0` task (`IsaacLab/source/isaaclab_tasks/.../manipulation/lift/`) into `hearth/tasks/lift_cup/`; state-machine reference: `IsaacLab/scripts/environments/state_machine/lift_cube_sm.py`.

### 2026-07-02 — Day 0
- Repo scaffolded per week-1 spec §2.
- Local machine: macOS (no NVIDIA GPU) → all sim work runs on a cloud RTX instance; local is for coding (Remote-SSH), notes, viewing streamed output.
- Project named `hearth`, git repo created locally.
- TODO: create cloud GPU account (RunPod or Lambda), create private GitHub remote, push.
