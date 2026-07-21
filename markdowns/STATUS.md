# STATUS — living handoff doc

**Purpose:** start any new work session (human or Claude) by reading this file top to bottom, then `environment.md` (how to rebuild/restore the cloud box) and `NOTES.md` (running log + spend). This file says *where we are* and *exactly what's next*. Update it at the end of every working day.

**Project:** `hearth` — photorealistic synthetic training data for household robot manipulation. Isaac Sim 5.1.0 + Isaac Lab v2.3.2 (pinned). 6-week sprint to: 10k domain-randomized Franka cup-grasp episodes, LeRobot format, web viewer, writeup + video. Full rationale: `robot-sim-6-week-plan.md`; week-1 spec: `week1-requirements-and-steps.md`; platform decision: `simulator-comparison.md`.

---

## Current state (updated 2026-07-21 session 2: **PART B M1 FLUID BLOCKER SOLVED — particles collide + pool; remaining M1 is tuning**)

- **Part B Milestone 1 fundamental blocker CRACKED.** Particle fluid falls, collides with the container, pools stably, renders, positions USD-readable (`hearth/scripts/fluid_sandbox.py`, committed). Root cause was `isaacsim.core` `SimulationContext` not wiring particle↔collider collision into PhysX; **fix = low-level `omni.physx` simulation-interface stepping** (`attach_stage`+`simulate`+`fetch_results`) + fabric extension off + TGS/GPU-dynamics + `add_ground_plane` + cm units. Full recipe in NOTES + plan-b doc.
- **NEXT: finish M1 (tuning, no blockers) then M2/M3.** Remaining M1: finer particles (reduce contact_offset), `add_physx_particle_isosurface` for a liquid look, open **registry cup** container (visible fluid + cavity pooling), tilt source→target pour. Then M2 (robot scripted pour ≥60% + measure per-episode cost) → M3 (generation). All instance work; steps 2–8 in `plan-b-requirements-and-steps.md`.
- **Instances:** none running (M1 instance terminated via API after the breakthrough).

## Previous state (2026-07-21 session 1: PART B PLANNED + FLUID FEASIBILITY PROVEN — Milestone 1 next)

- **Plan-2 (training/verification) deferred to another team member** (user decision 2026-07-21) — we continue building the generation catalog. Part B = pouring; approved plan + working doc **`markdowns/plan-b-requirements-and-steps.md`**.
- **Fluid feasibility spike DONE (2026-07-21):** PhysX PBD fluids work in our install — clean `particleUtils` API (maps 1:1 to plan-1 Part B), particles simulate as fluid, Replicator render works, ~1000 particles cheap. WIP spike committed: `hearth/scripts/fluid_sandbox.py`. **The one open wall = the `omni.physx.fabric` extension** (fabric on → particle positions in Fabric, USD reads frozen; `ParticleDemoBase` disables it). Full findings + the fix path in NOTES + the plan-b doc.
- **NEXT: Part B Milestone 1 (fluid sandbox) — needs an instance.** Disable `omni.physx.fabric`, replicate the demo's `setup_physics_scene`, get fluid to fall+collide+pool in a box basin then a registry cup (USD-readable positions), fix the Replicator camera framing, tilt source→target. This is the make-or-break gate; **no pour-task code until it passes** (steps 2–8 in the plan-b doc). Provision an A10, restore per `environment.md`, iterate `fluid_sandbox.py`.
- **Instances:** none running (pouring instance 64.181.230.198 terminated via API after the spike — idle-billing during Mac-side planning is waste).

## Previous state (2026-07-19 morning: A2 MILESTONE 4 SHIPPED — `hearth-right-cup-5k` on NFS; instance TERMINATED via API)

- **`datasets/hearth-right-cup-5k` (NFS): 4,892 eps / 2.9 M frames / 57.6 % success / 8 kitchens**, every episode outcome-classified (righted 68 % · miss 10 % · slip_during_rotation 9 % · rolled_away 9 % · placed_but_toppled 3 %), **handled 41 % vs handleless 80 %** (handle snags the perpendicular grasp — headline behavioral finding). Verified three ways: per-batch stage-1 audits (2.0 % total rejection enforced at conversion) · stage-2 audit **4,892/4,892 clean** · full packet scan (5,815,514 = exactly 2× frames). Card: **`DATASET-RIGHT-CUP.md`**; 100-ep sample in the viewer (`right-cup-5k`). Known limitation on the card: 59 distinct cups (MultiUsd binds assets per env at startup — per-run axis; fix = more smaller batches or per-reset swapping).
- **Instance terminated via Lambda API (verified `terminating`)** after pre-terminate checklist; session logs archived to `instance-state/logs-20260719/`. Righting-run cost ≈ $29 / ~22 h (two recovered incidents documented in NOTES + guarded in the driver: `timeout -k` for Kit shutdown-hangs, rc-124 manifest check, task-gated audit heuristics).
- **User QA queue:** viewer (`npm run dev`) → `right-cup-5k` sample + stats page · `DATASET-RIGHT-CUP.md` · commit history (all local).
- **Next:** plan-1 Part B (pouring) planning round; A2 polish items (per-episode cup variety, handle-aware grasp site for handled cups, DESCEND-timeout tuning).

## Previous state (2026-07-18 morning: OVERNIGHT — plan-1A step 9 GATES GREEN + A2 registry & righting MILESTONES 1–3 DONE)

- **⚠️ INSTANCE 163.192.55.192 IS IDLE AND READY TO TERMINATE** — pre-terminate checklist done (processes killed, caches + session logs re-rsynced to `instance-state/`, GPU at 0 MiB). No API key on file, so please click Terminate in the Lambda console. Total overnight instance time ≈ 7.5 h ≈ $5.60.
- **Plan-1A step 9 (instance gates): ALL GREEN.** Top-down regression 20/20 · side grasp 85 % (two fixes: 40° front-hemisphere approach; SM_Mug_A2 root=center so grasp z 0.010) · 60-ep mixed run with every feature: 0 % audit rejection, 310 eps/hr, `--audit require` conversion + merged reports, stage-2 audit clean → set pulled to Mac + in the viewer (`lift-cup-mixed60`) · **5k-set audit: 139/5000 = 2.78 % label flags — the audit independently found the documented early-release caveat** (writeup number) · fabric/tablecloth + distractor-count + strategy/speed/pause params all recorded per episode.
- **Plan-A2: milestones 1–3 done.** Cup registry: **300 cups (93 % gen pass rate), 300/300 sim-gauntlet pass**, coverage on target (58 % handled, balanced profiles, 6–14 cm, 38–500 g) — `assets/cups` (Mac + NFS), preview at **`media/cups-preview.rrd`** (open in rerun viewer). Objaverse eval split: 15 CC-BY mugs. Righting: registry cups fixed-pose **70 %**, randomized **90 %** (bars: 70/60). Working docs: `plan-a2-requirements-and-steps.md` (incl. the canonical-YCB-mug finding — **the lift task's cup.usd has referenced the domed-bottom YCB scan since day 3**; registry cups are the go-forward), debug trail in NOTES.md.
- **User QA queue:** open `media/cups-preview.rrd` · `npm run dev` → landing (audit column), stats `?d=lift-cup-mixed60` (outcome/strategy/tablecloth charts) · review the canonical-cup finding · commit history is 10 commits from last night, all pushed to local main only.
- **Next session:** righting failure-mode taxonomy in `outcome.py` (righted/rolled_away/slip_during_rotation/placed_but_toppled) before generating the 5–10k righting set; handled-vs-handleless success breakdown; optional canonical-asset rebuild with proper unit handling.

## Previous state (2026-07-18: PLAN 1 PART A STARTED — dataset quality upgrades)

- **Plans 1–3 written** (`markdowns/plan-1-dataset-generation.md`, `plan-2-training-verification.md`, `plan-3-infrastructure.md`). Plan 1 Part A (audits, coverage, outcome taxonomy, trajectory diversity) is in progress — working doc with step checkboxes: **`markdowns/plan1a-requirements-and-steps.md`**. Agreed: 10k regen deferred until Plan 2 needs it; steps 1–4 are Mac-only, sim work batches into one instance session (step 9).
- **Step 1 DONE (2026-07-18): shipped-dataset audit** — new `hearth/data/audit_common.py` (shared thresholds/verdicts/report schema) + `hearth/data/audit_dataset.py` (lerobot-free, C1–C6 checks incl. full video decode). Both local 100-ep sets audit **clean** (`audit_report.json` now in each dataset root); planted defects (NaN/teleport/dropped-frame/mislabel/black/frozen) all caught. Note: demo-v2's 0 label flags is *correct* — all 17 early_release eps are labeled failure post release-window fix; the ~2.8 % caveat is in the 5k set (audit in step 9).
- **Steps 2–8 + 10 DONE (2026-07-18, same session — all Mac-side work of plan-1A is code-complete).** Step 2: audit + coverage in viewer (stats `?d=` picker, outcome/strategy/tablecloth/HDRI charts, audit tiles/columns; `next build` clean, **visual QA pending user**). Step 3: `outcome.py` classifier (9 fixtures pass). Step 4: `audit_intermediates.py` (7 planted defects caught). Step 5: converter `--audit`/`--label_policy` + report merging. Step 6: recorder extras + outcome-at-flush in run_grasp (Mac round-trip verified). Step 7: strategy variants (side grasp/speed jitter/pauses — defaults regression-identical, **untested in sim**). Step 8: tablecloth axis + distractor count (fabric downloads verified). Step 10: camera-realism knobs declared unwired.
- **NEXT: plan-1A step 9 — one instance session (~2–3 h)**, checklist in `plan1a-requirements-and-steps.md`: fabric PBR fetch → 8-ep extras smoke + intermediates audit on real recording → 20-ep top-down regression gate → 20-ep side-grasp gate (tune `side_grasp_z`/clearance) → 60-ep mixed run → convert `--audit require` → sync to Mac → stage-2 audit + viewer rebuild + user QA. Also audit the 5k set on NFS while the instance is up (expect ~2.8 % label flags — the honest number for the writeup).

## Previous state (2026-07-15 evening: **REALISM SPRINT SHIPPED** — kitchen demo set live in viewer)

- **Realism sprint** ✅ (2026-07-15, second instance session, ~4.5 h ≈ $3.40, instance API-terminated) — kitchen HDRI domes (7 curated, per-run axis), textured floor, PBR tables, grounded arm (pedestal + full-height table block), 3 distractor mugs. Gate 20/20 (100%). Debug trail in NOTES (libGLU zombie, env_ids=None, floor height, props path, 100x MultiUsd-scale mugs — scale/color randomization on props parked). **`datasets/hearth-lift-cup-demo-v2`**: 100 eps / 4 kitchens / 39% labeled failures, on NFS + Mac; viewer repointed — failure filters live. Old gray-void sets remain for the pipeline-progress story.
- **Next:** user QA of the kitchen viewer -> then the held ship-items: 512² showcase + video (next instance session), deploy, WEEK5/6 wrap + tags, checkpoint meeting.

- **W6 (partial)** ✅ — `WRITEUP.md` drafted (the 2–3-page checkpoint document: problem, results, $1.40/1k economics, competitive positioning vs ABC/Bifrost/RoboCasa365, 5-step roadmap incl. prompt-to-data + correction loop). Remaining W6: 60-s video (instance session), optional BC-policy stretch (GPU day), then the PhD-friend checkpoint with its three asks.
- **User decisions (2026-07-15):** viewer v1 = good enough for demo (no more UI work now) · scenario-as-code API deferred · **prompt-to-data** recorded as the phase-2 headline (week5 doc + writeup + roadmap) · no 10k for now.
- **`improvements-roadmap.md`** — consolidated post-sprint backlog (A: ship items; B: data quality; C: product bets; D: realism track). **Priority decision 2026-07-15: deploy + further datasets ON HOLD until realism lands.**
- **Realism-sprint prep DONE (Mac-side, commit 90381a2), sim-validation PENDING.** Ready: `fetch_hdris.py` (Poly Haven CC0, domestic-not-studio filter — 62 interiors, kitchens first; download smoke-tested), `fetch_pbr_materials.py` (ambientCG Color+NormalGL+Roughness), events: `set_dome_hdri` (per-RUN — dome is global; batches rotate it), `randomize_distractors` (recorded poses, disjoint y-bands), PBR-aware `randomize_table_texture`; env cfg wires all three gated on asset dirs; `run_batched_generation.py` + `aggregate_batches.py` (B1 fix: fresh process per batch → startup axes + HDRI vary; interleaved conversion; optional intermediate deletion).
- **Next instance session (realism sprint, ~2–3 h):** (1) fetch HDRIs 4k + PBR sets to NFS (`assets/hdris`, `assets/pbr`); (2) build 2–3 distractor props into `assets/props/` via `build_cup_asset.py --mug <Props/...> --out assets/props/<name>.usd` (bowls/plates from Isaac props — check widths vs bands); (3) livestream pixel-QA with user: HDRI intensity (`RAND.hdri_intensity`), dome-prim path check (term warns if not found), distractor bands, PBR look; (4) 20-ep gate run + grasp-rate check (distractors may perturb physics); (5) batched regen of the demo set (e.g., 4×25 eps → 4 kitchens) → rebuild viewer data. THEN the held items: video/showcase/deploy/checkpoint.

- **W5 Day 1** ✅ (2026-07-15 overnight) — **episode viewer v1 live**: `viewer/` (Next.js 15, no UI deps), `npm run dev` → localhost:3000 (or next free port). Landing = hero + scenario-as-code teaser + stat tiles + full dataset card; `/browse` = thumbnail grid + filters (outcome, failure_mode, texture, cup-scale) + modal with both cams looping + full params table w/ color swatch. Data prep: `hearth/scripts/build_viewer_data.py` (pandas+ffmpeg only, no lerobot — works on the Intel Mac; h264 clips because source AV1 won't play in Safari) → `viewer/public/data/lift-cup-100ep/` (git-ignored, 18 MB, regenerable).
- **W5 remaining:** stats/charts page (use per-episode params for distributions), 512² showcase set once an instance goes up (slots into the viewer as a second dataset), polish + deploy for a shareable link (Vercel or similar — decide with user), scenario-as-code section is teaser-only (real API wrapper = the ~1-day week-5 task from the master plan).

- **W3 Days 3–5** ✅ (2026-07-14, overnight autonomous session) — visualizer pixel-QA done (user-verified via rerun .rrd; viewer pinned to SDK version 0.26.2 in the Mac venv `~/.venvs/hearth-lerobot`); **100-ep dataset** recorded (1,302 eps/hr — zero recording tax), converted (parallel shards + `aggregate_datasets`, 301 eps/hr), loader-verified, decode 529 frames/s, on NFS (`datasets/hearth-lift-cup-100ep`) + synced to Mac. DATASET.md + WEEK3.md written. Tag `v0.3-week3`.
- **W4 Day 1** ✅ — failure injection in `grasp_controller.py` (`--fail_frac`; offset_grasp / early_release / shallow_descend, params recorded per episode): 24-ep pilot @ 0.5 → 25% actual failures, all modes frame-QA'd (strips + .rrd for user re-check). **W4 Day 2** ✅ — `convert_parallel.py` (shard converters + official aggregation, corrupt-episode skip, params reindexed by dataset position with `source_episode_index`). Codec investigation: keep **libsvtav1** (NVENC 5 dB worse, encoding was never the bottleneck — NOTES).
- **W4 Days 3+4** ✅ (2026-07-14) — **5k dataset SHIPPED**: `datasets/hearth-lift-cup-5k` on NFS, 5,000 eps / 2M frames / 15 GB, 35.1% labeled failures, verified 3 ways (episode probe, full ffmpeg packet scan, 3× DataLoader @ 1,390 f/s). End-to-end ~7.5 h wall via interleaved record‖convert waves ≈ **$1.40/1k episodes**. Full timings table + failure-mix stats in NOTES.md.
- **Remaining for user:** pixel-QA failure .rrds (`datasets/w4-rrd/` on Mac) · **terminate instance** (nothing left running; caches re-rsynced? → do pre-terminate checklist) · RunPod card retry before any 10k top-up · optionally sync the 15 GB 5k set to the Mac (100-ep set is already there).
- **User QA verdict (2026-07-15):** failure episodes ✅; 256² judged too low for human-facing surfaces → **resolution knob added** (`CamCfg`/`HEARTH_CAM_RES`/`--cam_res`), early-release window tightened to ≤1.0 s. Training sets stay 256² (policy-standard); next instance session adds a 512² showcase set (~200–500 eps) + 512² throughput benchmark — folded into week-4 plan "Post-QA additions".
- **W4 remaining:** Day 5 = WEEK4.md + tag `v0.4-week4`; optional 10k top-up at 256² (`fail_frac 0.3`; needs batched delete — 1.57 TB intermediates) + the 512² showcase run.
- **W3 Day 2** ✅ (2026-07-14) — `hearth/data/` recorder + converter + alignment checker; `run_grasp.py --record`. **Obs/action alignment proven** (gripper-causality + HOME-echo witnesses; two real bugs found & fixed: dummy-action gripper close, stale-HOLD first action). **10-ep dataset on NFS** (`datasets/hearth-lift-cup-10ep`): loader-verified, 9/10 success (failure kept), params.parquet with filterable columns. Depth: +104 MB/ep → ship RGB-only (capture path works). Numbers + gotchas in NOTES.md.
- **W3 Day 1** ✅ (2026-07-13/14) — **two-stage pipeline decided by necessity**: `isaaclab` pins `numpy<2` + `gymnasium==1.2.1`, irreconcilable with lerobot 0.4.4 (v3). New conda env `lerobot` on NFS (lerobot 0.4.4, torch 2.10, numpy 2.2.6); `hearth` sim env untouched (verified against freeze snapshot after a rolled-back one-stage attempt). Spike ✅: v3 write → `finalize()` → load → decode → **params sidecar** (`params.parquet` keyed by `episode_index` — `save_episode()` has no custom columns). Loader returns CHW float32; codec = SVT-AV1. Details: NOTES.md + environment.md.
- **W3 Day 3 next:** DataLoader batch iteration + dtype/range checks (instance), then LeRobot visualizer pixel-QA on the 10-ep set (Mac or port-forward — needs user's eyes), fix what the round-trip exposes.
- **Instance state:** Lambda A10 at 159.54.178.170 was ON for this session — terminate if stepping away (or continue to Day 3).

- **W2 Day 1** ✅ — physics randomization (yaw/scale/mass/friction via event manager, ranges in `randomization.py`): **19/20 (95%)**. Cup scale capped at 0.82 (gripper-width collision — NOTES.md).
- **W2 Day 2** ✅ — appearance randomization (cup color, 8 table textures, per-env key light via custom term in `events.py`): **9/10 (90%)**, visually verified on stream. Table is now a kinematic-RigidObject slab (texture term needs `.cfg`; old table was instanceable).
- **W2 Day 3** ✅ — 2 TiledCameras (RGB+depth, 256×256) + pose jitter; debug gizmos removed from frames; **sideways-mug bug found & fixed** (YCB = Y-up; asset rebuilt upright — prior metrics were for a lying mug); upright gate **16/20 (80%)**; throughput ≈ 1,300 eps/hr @ 8 envs 2 cams (details NOTES.md).
- **W2 Day 4** ✅ — per-episode PARAMS JSON lines (recordable randomization: own visual terms replaced Replicator ones); **cup asset = SM_Mug_A2** (YCB scan had domed bottom → deterministic 35° handle-lean; authored mug 10/10 upright); **gate 19/20 (95%) full randomization**; `media/week2-grid.png` done.
- **W2 Day 5** ✅ — WEEK2.md written; RoboCasa365 differentiation notes + LeRobot **v3** schema pre-check in NOTES.md (week 3 must write via the `lerobot` library API, chunked parquet+MP4 format). Tag `v0.2-week2` ⏳ (user).
- **Week-3 kickoff:** detailed day-by-day plan in **`week3-requirements-and-steps.md`** (created 2026-07-11). Summary: Day 1 lerobot install + API spike (torch-conflict risk, two-stage fallback), Day 2 `EpisodeRecorder` + `--record` (obs/action alignment!), Day 3 round-trip via LeRobot loader+visualizer, Day 4 the 100-episode dataset + DATASET.md card, Day 5 WEEK3.md + tag `v0.3-week3`. Schema frozen in the plan (state 16-d, action 8-d, 2 RGB cams @ 50 fps, params as metadata, failures kept).

### Done
- **Day 0** ✅ — repo scaffolded (`hearth/` package skeleton per week-1 spec §2), Lambda account working (RunPod payment failed — card declined; retry before week 4).
- **Day 1** ✅ — full stack verified end-to-end:
  - Lambda **A10 24 GB** instance ($0.75/hr) + persistent NFS filesystem **`hearth`** mounted at `/lambda/nfs/hearth` (region-locked to instance's region; ~$0.20/GB/mo, currently 29 GB).
  - Isaac Sim **5.1.0** (pip) + Isaac Lab **v2.3.2** in conda env `hearth` (Python 3.11, torch 2.7.0+cu128) — all on the NFS filesystem, survives instance termination.
  - **Proof artifact:** `videos/Isaac-Lift-Cube-Franka-v0-episode-0.mp4` (720p, rendered headless via our `hearth/scripts/record_video.py`).
  - GUI livestream (WebRTC) working to the Mac client; watched the shipped lift-cube state machine pick cubes live.
  - Three install bugs fixed & documented in `environment.md` (conda ToS, flatdict/setuptools, **missing libGLU → renderer SIGKILL**).
- Instance **terminated**; nothing running; only storage billing (~$6/mo).
- **Day 2** ✅ (2026-07-11) — study day done, understanding verified by Q&A; study log with all four exit artifacts (USD glossary, manager pipeline, IK-Abs action-space choice, LeRobot features sketch) is in NOTES.md.
- **Day 3** ✅ (2026-07-11) — `Hearth-Lift-Cup-v0` registered and stable (cup rests with zero jitter, verified headless + livestream). Cup = `assets/cup/cup.usd`, a wrapper referencing the bundled YCB mug with our physics (convex decomposition, 0.3 kg) — built by `hearth/scripts/build_cup_asset.py`. `hearth` is now pip-installed editable on the instance. New: `view_scene.py` (hold-still viewer). Proof artifact: `media/day3-lift-cup-scene.png`.
- **Restore delta for new Lambda image** (see environment.md): driver comes preinstalled now, but install `libnvidia-gl-580-server libnvidia-encode-580-server libnvidia-decode-580-server libnvidia-fbc1-580-server` or rendering/streaming fail. Streaming client: update server IP field each launch.
- **Day 4** ✅ (2026-07-11) — scripted grasp: **5/5 fixed-position**, zero state timeouts. Two canceling bugs found & fixed (moving lift target; inflated success baseline) — see NOTES.md attempt log.
- **Day 5** ✅ (2026-07-11) — **20/20 (100%) on randomized spawns** (±10×±25 cm, 8 envs). No tuning needed. Video: `videos/week1/week1-four-grasps.mp4` (4 consecutive successes, 32 s, 720p). `run_grasp.py` gained `--video`. **WEEK1.md written.**
- **Week-1 exit checklist:** scene stable ✅ · ≥50% randomized ✅ (100%) · success function ✅ · video ✅ · WEEK1.md ✅ · tag `v0.1-week1` ⏳ (user)

### Not done / open items
- **Repo has uncommitted work** — user handles git commits personally. Everything from Day 0+1 awaits a commit (+ no GitHub remote yet).
- No custom task code yet (`lift_cup_env_cfg.py`, `grasp_controller.py`, `success.py` are empty stubs — that's Days 3–4).

### Key facts a new session needs
- Local machine = Mac (no NVIDIA GPU): coding, notes, git, viewing videos/stream only. All sim runs on the cloud instance.
- SSH: `ssh ubuntu@<instance-ip>` (key `~/.ssh/id_ed25519`; new IP each instance).
- **Fresh-instance restore** (~15 min): follow `environment.md` — apt driver `nvidia-driver-580-server` + reboot + graphics libs (libGLU etc.), rsync caches back from `/lambda/nfs/hearth/instance-state/`, conda env is already on NFS. Attach the `hearth` filesystem at launch (same region!).
- **Livestream recipe** (days 3–4 tuning): `export LIVESTREAM=1 PUBLIC_IP=<ip>` then run the script; client connects to port 49100. Firewall rules already saved account-wide (TCP 49100 + UDP 47998 from home IP `84.86.102.195/32` — update if home IP changes).
- Ops gotchas (details in `environment.md` "Ops notes"): run everything in tmux; `pkill` self-match trap; invoke `python` directly not `isaaclab.sh -p` when using `timeout`; **terminate instance every time you step away**; log spend in NOTES.md.
- Budget so far: ~$11 of cloud spend (week-1 target ≤ $20 on the pricier Lambda A10).

---

## Week 1 — remaining days, exact plans

### Day 2 — Study day (instance OFF, ~5–6 hrs, all local)

Time-boxed reading; capture notes in `NOTES.md`. A local shallow clone of IsaacLab v2.3.2 lives at `vendor/IsaacLab` (git-ignored) for source reading on the Mac.

1. **USD basics — 1.5 h.** Prims, stages, layers, references, Xforms; how Isaac composes scenes. Sources: NVIDIA "Learn OpenUSD" intro modules; Isaac Sim docs → "OpenUSD Fundamentals". Goal: *reading* fluency only.
2. **Isaac Lab architecture — 2 h.** Docs (v2.3.2!): Task Design Workflows (ManagerBased vs Direct); InteractiveScene tutorial; **Event manager** (week 2's core tool); then read the lift task source end-to-end in the local clone:
   - `vendor/IsaacLab/source/isaaclab_tasks/isaaclab_tasks/manager_based/manipulation/lift/` (esp. `lift_env_cfg.py`, `config/franka/joint_pos_env_cfg.py`, `config/franka/ik_abs_env_cfg.py`, `mdp/`)
   - `vendor/IsaacLab/scripts/environments/state_machine/lift_cube_sm.py` (Day 4's template — note it uses IK-Abs actions + `PickSmState` machine)
3. **Manipulation minimum — 1.5 h.** FK vs IK, EE pose, grasp pose, differential IK. Read Isaac Lab docs page on `DifferentialIKController` + any short FK/IK explainer.
4. **LeRobot format — 30 min.** HuggingFace `lerobot` docs: `LeRobotDataset` structure (episodes, features dict, video/state/action streams). Only enough to keep week-3 schema compatible.

**Exit criteria:** NOTES.md contains a study log with (a) 5-line USD glossary, (b) a diagram/paragraph of how a ManagerBased env's managers relate (scene, actions, observations, events, terminations), (c) chosen action space for our task (IK-Abs, mirroring lift_cube_sm), (d) LeRobot features dict sketch for our episodes.

### Day 3 — Custom scene: cup on table (instance ON, ~5–6 hrs)

1. Launch instance (A10, attach `hearth` fs) → restore per `environment.md` (~15 min).
2. Copy lift task → `hearth/tasks/lift_cup/` with our own gym ID `Hearth-Lift-Cup-v0` (follow how `isaaclab_tasks` registers via `gym.register` in `config/franka/__init__.py`). Never modify library code.
3. Cup asset: check Isaac/NVIDIA bundled props for a mug first (search the Isaac Sim asset browser / `omni.isaac.assets` paths); else Objaverse OBJ → USD via Isaac importer. **Convex decomposition** collider (cup is concave), mass ~0.3 kg, height ~9 cm.
4. Swap cube→cup in env cfg; table + wood texture + one dome light (minimal — realism is week 2).
5. **Success criterion:** scene loads, cup rests stably ≥10 s, no jitter (livestream to watch it). Screenshot into repo.
6. Update STATUS.md + NOTES.md; commit; **terminate instance**.

### Day 4 — Scripted grasp (instance ON, ~6–8 hrs, hardest day)

1. `hearth/tasks/lift_cup/grasp_controller.py`: state machine `HOME → PRE_GRASP (10 cm above) → DESCEND → CLOSE → LIFT (+10 cm) → HOLD (2 s)`, modeled on `lift_cube_sm.py` (IK-Abs action space; transitions on EE-pose error < threshold or timeout).
2. Read cup pose from sim state (privileged access — correct for data generation).
3. Cup grasp pose: side grasp on body/rim usually beats top-down; tune approach offset + gripper width; log every attempt's params in NOTES.md.
4. `hearth/utils/success.py`: `success = cup_z > table_z + 0.08 AND gripper closed ≥ 60 steps` (this exact function becomes the week-3 episode label).
5. **Success criterion: 5 consecutive successful grasps from fixed cup position.**
6. Update docs, commit, terminate.

Troubleshooting cheatsheet: gripper closes early → tighten transition thresholds; cup slides → friction material ≥1.0 on fingers+cup; IK oscillation → smaller pose deltas.

### Day 5 — Variation + recording + report (instance ON, ~4–5 hrs)

1. Randomize cup spawn in 30×30 cm region via Isaac Lab **event manager** (reset-mode event term in the env cfg — NOT custom code; week 2 builds on this).
2. `hearth/scripts/run_grasp.py --episodes 20` → success-rate logging. **≥50% passes** (≥70% bonus; don't over-tune).
3. `record_video.py` (exists, working) pointed at `Hearth-Lift-Cup-v0` + grasp controller → 3–4 clean successes, nice angle, MP4 ≥720p, sync local.
4. Write `WEEK1.md` (what works, success rate, tuning notes, known issues, week-2 entry points). Tag `v0.1-week1`, push.
5. Terminate; log week-1 total spend.

**Week-1 exit checklist:** custom scene stable ✅/❌ · ≥50% over 20 randomized episodes ✅/❌ · success function exists ✅/❌ · video ✅/❌ · tag + NOTES + WEEK1 ✅/❌

---

## Weeks 2–6 (summary — detail lives in robot-sim-6-week-plan.md)

- **W2 randomization:** detailed day-by-day plan now in **`week2-requirements-and-steps.md`** (created 2026-07-11). Summary: one `RandomizationCfg` dataclass driving event-manager terms (cup pose/scale/color, table texture, lights, friction/mass) + 2 TiledCameras w/ RGB+depth + per-episode sampled-param recording. Exit: one command → diverse episodes ≥50% success + `media/week2-grid.png`.
- **W3 data pipeline:** per-episode RGB(2 cams)+depth+proprio+actions+success+randomization params → LeRobot format; round-trip through LeRobot loader/visualizer. Exit: 100-episode dataset verified.
- **W4 scale:** headless vectorized envs, 5–10k episodes incl. 20–30% deliberate failures; track episodes/hour (goes in writeup). Consider switching back to RunPod A6000 ($0.49/hr) if payment fixed. Exit: 10k dataset + cost figure.
- **W5 viewer:** Next.js episode browser (play videos, filter by params/success) + dataset card. Exit: shareable link.
- **W6 packaging:** 2–3 page writeup, 60-s video, stretch: BC policy (LeRobot ACT) trained on the data. Then the PhD-friend checkpoint: data review + 3–5 lab intros.

---

## Conventions (from day 1, non-negotiable)

- Every sim script accepts `--headless` and `--num_envs`.
- Tunables live in config dataclasses, not inline constants.
- Randomization goes through Isaac Lab's event manager, never hand-rolled.
- Commit daily (user does the committing); update STATUS.md + NOTES.md before ending a session; terminate the instance when stepping away.
