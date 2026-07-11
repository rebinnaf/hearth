# Running Log

Decisions, links, learnings, and cloud spend tracking. Newest entries at the top.

## Cloud spend log

| Date | Provider | Instance | Hours | Cost | Notes |
|------|----------|----------|-------|------|-------|
| 2026-07-11 | Lambda | A10 24GB @ $0.75/hr | ~2.5 | ~$2 | Days 4+5 in one session: grasp 5/5 fixed, 20/20 randomized, video recorded ✅ |
| 2026-07-11 | Lambda | A10 24GB @ $0.75/hr | ~2 | ~$1.50 | Day 3: cup task built+verified, livestream check; terminated same night ✅ |
| 2026-07-02/03 | Lambda | A10 24GB @ $0.75/hr | ~10 | ~$7.50 | Day 1 install+verify; incl. overnight idle — terminate promptly next time! |
| 2026-07-03 | Lambda | A10 24GB @ $0.75/hr | ~2.5 | ~$2 | GUI livestream session: watched shipped lift-cube state machine run live; WebRTC recipe documented |

## Log

### 2026-07-11 — Week 2 Day 2 ✅ (appearance randomization, 9/10 = 90%)

Every reset now re-rolls: cup color (RGB floor 0.15), table texture (8 CC0 materials from ambientCG on NFS `assets/textures/`), per-env key light (intensity 5k–80k, 3000–7500 K, ±35 cm position) over a dimmed dome. Verified visually on livestream (user sign-off) + 9/10 grasp gate (appearance is physics-neutral ✓).

Integration lessons:
- `randomize_visual_texture_material` requires an asset with `.cfg` → plain `AssetBaseCfg` fails (`XformPrimView has no attribute cfg`). Fix: table = **kinematic RigidObject** slab (immovable, but first-class asset). Also replaced instanceable SeattleLab table (per-env materials can't stick on instanced prims).
- No shipped light-randomization term → custom `hearth/tasks/lift_cup/events.py::randomize_key_light` (event-manager term, per-env `{ENV_REGEX_NS}/KeyLight` sphere light, blackbody color from Kelvin).
- Visual terms need `--enable_cameras` (Replicator); they silently no-op visually without a renderer.

### 2026-07-11 — Week 2 Day 1 ✅ (physics randomization, 19/20 = 95%)

Wired into the event manager, all ranges from new `RandomizationCfg` (`randomization.py`): cup yaw (full circle), cup scale (prestartup mode + `replicate_physics=False`), cup mass 0.2–0.5 kg, friction/restitution materials on cup + fingers (64 buckets). `--fixed` now pins yaw too.

Attempt log:
1. scale (0.7, 0.9): **15/20 (75%)**, 9 DESCEND stalls — passed the ≥70% gate but dirty.
2. Tried grasp_z_offset 0→0.015 (table-jam theory): **12/20 (60%)**, 11 stalls — WRONG theory, reverted. Real cause: at scale 0.9 the mug body ≈ 7.4 cm vs 8 cm gripper opening → fingers hit the cup during descent.
3. Scale capped (0.65, 0.82), offset back to 0: **19/20 (95%)**, 7 residual DESCEND stalls (handle at unlucky yaw brushes a finger; recovers). Stopped per no-over-tune rule.

Known issue (accepted): ~25% of episodes stall ≤3 s in DESCEND at handle-adverse yaws; grasp still succeeds. Revisit only if week-4 throughput hurts.

### 2026-07-11 — Day 5 ✅ COMPLETE → WEEK 1 DONE (2 days early)

- **20/20 (100%) on randomized spawns** (event-manager randomization, ±10×±25 cm, 8 envs) — Day 5 gate was ≥50%. Stopped tuning per plan.
- Video: `videos/week1/week1-four-grasps.mp4` — 4 consecutive randomized successes, one 32 s 720p clip (`run_grasp.py --video`; gym RecordVideo doesn't cut between auto-resetting vector episodes — fine for this deliverable).
- WEEK1.md written (results, bug story, week-2 entry points). Awaiting user: commit + tag `v0.1-week1`.

### 2026-07-11 — Day 4 ✅ COMPLETE (5/5 fixed-position grasps, zero timeouts)

Code: `grasp_controller.py` (HOME→PRE_GRASP→DESCEND→CLOSE→LIFT→HOLD, vectorized torch instead of the template's warp kernel — same semantics, hackable), `success.py` (SuccessTracker: rise ≥0.08 from *rest* + 60-step genuine hold w/ finger-gap check), `run_grasp.py` (episode runner, `--fixed` for the day-4 gate). Env cfg: cup scale 0.8 (YCB mug body ≈ full 8 cm gripper opening — wouldn't fit!), episode 5 s → 8 s.

Attempt log (grasp tuning journal, per plan):
1. **5/5 but every episode timed out in some state.** Params: pre_grasp 0.10, grasp_z_offset 0.0, lift 0.10, thr 0.01, top-down grasp. Success was real but dirty.
2. Instrumented: all timeouts in **LIFT** — its target "cup + 0.10" was computed *live*; the cup rises with the hand so the target climbs away forever; the arm chased it through HOLD (unbounded climb, masked as success).
3. Froze lift target at CLOSE→LIFT → clean flight but **0/5**: exposed second bug — success baseline was taken at reset, when the cup still hangs at spawn height (z 0.055 vs settled 0.028), inflating the bar by 2.7 cm; the honest +0.10 lift missed it by millimeters. Two bugs had been canceling.
4. Baseline now taken when controller leaves HOME (cup settled), lift_height 0.10 → 0.15 for margin → **5/5, zero timeouts** ✅.

Lesson for the writeup: a "passing" run can be two bugs canceling — the fixed-position gate + per-state timeout accounting caught what a success-rate metric alone never would.

### 2026-07-11 — Day 3 ✅ COMPLETE

**`Hearth-Lift-Cup-v0` exists and is stable.** Success criterion verified two ways: headless run — cup settles at z=0.0349 and holds bit-identical for 200 steps (zero jitter); livestream — user watched 4 envs, mugs resting, arms calm, resets randomizing cup positions.

- Task code: `hearth/tasks/lift_cup/lift_cup_env_cfg.py` — single file inheriting `LiftEnvCfg`, reusing library `mdp`; IK-Abs actions; high-PD Franka; tunables in `CupCfg`. Registered as `Hearth-Lift-Cup-v0` + `-Play-v0` (4-env variant).
- Cup asset: bundled YCB mug is visual-only (no RigidBodyAPI; physics variant 404s). Built `assets/cup/cup.usd` (1.1 KB!) via `hearth/scripts/build_cup_asset.py`: wrapper stage referencing the remote mug + our physics opinions (RigidBodyAPI, mass 0.3 kg, **convex-decomposition** colliders). Library asset untouched — USD composition doing its job.
- `hearth` is now a pip package (pyproject.toml, `pip install -e` on instance) — fixes `ModuleNotFoundError` when running scripts by path.
- New script: `hearth/scripts/view_scene.py` — holds arm at current EE pose for livestream inspection (reused Day 4+).
- Infra: Lambda image variant changed — driver preinstalled but GL/Vulkan + NVENC userspace missing (black stream screen!); fixes in environment.md. Instance NAT'd now (private 10.x + public IP) — livestream still fine with PUBLIC_IP=<public>.
- Client gotcha: streaming client remembers the previous instance IP — update the server field every launch.
- Proof artifact: `media/day3-lift-cup-scene.png` (4 envs, mugs on tables, arms holding pose).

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
