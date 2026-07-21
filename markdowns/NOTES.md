# Running Log

Decisions, links, learnings, and cloud spend tracking. Newest entries at the top.

## Cloud spend log

| Date | Provider | Instance | Hours | Cost | Notes |
|------|----------|----------|-------|------|-------|
| 2026-07-13/14 | Lambda | A10 24GB @ $0.75/hr | ~13.8 | ~$10.40 | W3 D1–5 + W4 D1–4, overnight autonomous session: lerobot env + pipeline + 100-ep + **5k datasets** shipped & verified ✅ |
| 2026-07-11 | Lambda | A10 24GB @ $0.75/hr | ~4 | ~$3 | Week 2 Days 1–5: full randomization + cameras + asset swap + grid ✅ |
| 2026-07-11 | Lambda | A10 24GB @ $0.75/hr | ~2.5 | ~$2 | W1 Days 4+5 in one session: grasp 5/5 fixed, 20/20 randomized, video recorded ✅ |
| 2026-07-11 | Lambda | A10 24GB @ $0.75/hr | ~2 | ~$1.50 | Day 3: cup task built+verified, livestream check; terminated same night ✅ |
| 2026-07-02/03 | Lambda | A10 24GB @ $0.75/hr | ~10 | ~$7.50 | Day 1 install+verify; incl. overnight idle — terminate promptly next time! |
| 2026-07-03 | Lambda | A10 24GB @ $0.75/hr | ~2.5 | ~$2 | GUI livestream session: watched shipped lift-cube state machine run live; WebRTC recipe documented |

## Log

### 2026-07-15 — REALISM SPRINT ✅ (kitchen HDRIs + floor + PBR + distractors; grasp gate 19/20)

**Result:** frames now read as "robot at a home table" — kitchen/interior HDRI behind and lighting the scene (intensity **1000**, swept 300/1000/3000; 300 moody, 3000 washed), textured wood floor replacing the grid void, PBR tables (floor-ish sets excluded from tables: checker tiles read synthetic), 2 distractor mugs (own colors from prop USDs; occasional natural tip-overs). **Gate: 19/20 (95%) = pre-realism baseline** — the stack is visually transformative and functionally free.

**Debug trail (4 findings, all now documented/coded against):**
1. Fresh image lacked mesa/X11 userspace (libGLU) → renderer + MDL loading die, Kit **hangs as a zombie** instead of exiting (2¾ h at 0% CPU). environment.md now has ONE complete install command + an ldd gate check. Also: apt on fresh images needs `apt-get update` first.
2. Startup-mode event terms receive `env_ids=None` (= all envs) — set_dome_hdri crashed on `.tolist()`. Convention now noted in the term.
3. dress_floor first placed the visual floor at z=0.001 — **table-top height** — paving over the table (comment in code commemorates it). Ground is at −1.05.
4. Distractors silently absent: props built into `repo/assets/props` while cfg gates on `/lambda/nfs/hearth/assets/props`. Asset-gated features now print a wiring summary at env build (`[hearth] realism wiring: ...`) — silent skips hide path bugs.

Assets on NFS (all CC0): 40 indoor HDRIs @4k (Poly Haven — their "indoor" is studio-heavy; domestic-tags-minus-studio-gear filter yields 62 candidates, kitchens ranked first), 11 ambientCG PBR sets, 3 mug props (SM_Mug_B1/C1/D1 wrapped via build_cup_asset.py). New knobs: `HEARTH_HDRI` (pin), `HEARTH_HDRI_INTENSITY` (sweep). HDRI is a per-RUN axis (global dome prim) — batch generation rotates it (`run_batched_generation.py`).

Next: user livestream verdict → batched demo-set regen across ~4 kitchens → rebuild viewer data → then the held ship-items (video/showcase/deploy/checkpoint).

### 2026-07-14 — W4 Days 3+4 ✅ (**5,000-episode dataset shipped**) 

`datasets/hearth-lift-cup-5k` on NFS (15 GB): **5,000 episodes / 1,999,992 frames**, recorded at 1,100 eps/hr with `fail_frac 0.4` → injection exactly 40.1%, **35.1% labeled failures** (natural 1.0%; offset 84.6% / early-release 80.0% / shallow 93.1% fail rates — the 24-ep pilot's ~50% was small-sample noise; use fail_frac 0.3 for a 20–30% mix next time). 138 early-release eps (2.8%) released *after* the success latch → labeled success but cup drops at episode end; honest per the frozen definition, documented on the card; tighten release window to ≤1.0 s in future runs.

**Verification:** merge metadata ✓ · per-episode decode probe 5,000/5,000 ✓ · exhaustive ffmpeg packet scan of all 101 chunk files: **zero errors** · 3× DataLoader passes @ 1,390 frames/s. One initial DataLoader crash ("Could not push packet to decoder", worker 2, batch 64/8 workers) **did not reproduce** and the packet scan proves the files clean — transient torchcodec reader flake, noted on the card, not a data problem. Lesson: verify FILES (ffmpeg scan) before assuming data corruption from a reader traceback.

**Spend:** whole overnight session (W3 D1 wrap → 5k shipped) = 13.8 h A10 ≈ **$10.40**; NFS now 43 GB ≈ $8.6/mo. Cost of the 5k set alone ≈ $7 ≈ **$1.40/1k episodes** with interleaved waves (vs $3/1k sequential estimate).

### 2026-07-15 — W5 Day 1: viewer v1 + stats page; **data insight from our own charts**

Viewer v1 (`viewer/`, Next.js): landing w/ dataset card + scenario-as-code teaser, `/browse` (thumb grid, filters, dual-cam modal), `/stats` (six charts computed from the manifest; palette validated w/ dataviz six-checks vs our dark surface). Headless-Chrome screenshots eyeballed — grid sells the randomization variety well.

**Insight the histograms exposed:** `startup`/`prestartup`-mode axes (cup scale, mass, friction) are sampled **once per env per run** → a run at 8 envs contributes only 8 distinct values regardless of episode count; the 100-ep set's scale/mass histograms are 8 spikes, not distributions. Reset-mode axes (spawn, yaw, color, texture, light, cameras) resample every episode and look continuous. Implication for diversity claims + week-6 writeup: bulk runs should vary env seeds or restart in batches to widen per-env axes (the 5k run inherited the same 8-value quantization per axis!). Check whether Isaac Lab supports re-firing startup terms on schedule, else document as "8 body-variants per run" honestly.

### 2026-07-14 — Pipeline phase timings (optimization baseline, per user request)

All on Lambda A10 (24 GB, 30 vCPU), 2×256² RGB cams, ~400 frames/ep. "Contended" = GPU sim and CPU converters sharing the box (by design — that's the interleave).

| Phase | Config | Throughput / duration | Bottleneck |
|---|---|---|---|
| Isaac boot (headless, warm caches) | — | ~45–60 s | extension load |
| Recording, uncontended | 8 envs | **1,302 eps/hr** (100 eps in ~4.6 min) | GPU render |
| Recording, contended w/ 10 converters | 8 envs | **1,100 eps/hr** (−15%) | CPU steal |
| Recording, 4 envs (pilot, contended) | 4 envs | 604 eps/hr | fewer envs |
| Conversion, single process, local disk | libsvtav1 | **55–60 eps/hr** | per-ep stats + arrow map + PNG staging (~2 cores) |
| Conversion, single process, NFS out | libsvtav1 | ~40 eps/hr (10 eps ≈ 15 min) | NFS small-file IO — never again |
| Conversion, streaming_encoding | libsvtav1 | ~40 eps/hr | single encoder thread/cam |
| Conversion, single, GPU encode | h264_nvenc | ~52 eps/hr (+5 dB worse PSNR) | not the codec |
| Conversion, 8 parallel shards | libsvtav1 | **301 eps/hr** (2,500 s/100 eps... 1,176 s shards + 21 s aggregate) | linear-ish in workers |
| Conversion, 10+14 shards, 2 waves, contended | libsvtav1 | ~980–1,000 eps/hr combined | ~30 cores saturated, load 28 |
| — wave 1 final (10 workers, part-contended) | 2,500 eps | 23,436 s = **384 eps/hr** | |
| — wave 2 final (14 workers, mostly alone) | 2,500 eps | 16,686 s = **539 eps/hr** | |
| Aggregation (merge shards) | 8 shards / 100 eps | 21 s | file copy |
| Final A+B merge | 2×2,500 eps | 14 s | file copy |
| Decode (consumer side, shuffled) | batch 32, 4 workers / batch 64, 8 workers | 529 / **1,390 frames/s** | torchcodec |
| 5k end-to-end (record ‖ convert waves) | 8 envs + waves | **~7.5 h wall** (+1.5 h verification incl. corruption false-alarm) | conversion |

Optimization candidates (ranked): (1) profile the ~60 s/ep single-converter floor — per-episode stats compute looks suspect; (2) more vCPUs (RunPod A6000 48 GB may also allow 16 envs → ~2× recording); (3) skip PNG staging by feeding encoder directly (lerobot internals, revisit upstream later); (4) convert-while-recording waves already ~halve total wall time — formalize into one orchestrator command in week-4 Day 2 polish.

### 2026-07-14 (overnight) — W3 Days 4+5 ✅ → **WEEK 3 COMPLETE** · W4 Days 1+2 ✅

**Day 4 (100-ep dataset):** 100/100 success, **1,302 eps/hr recording** (= no-record baseline → zero recording tax), 15 GB intermediates, converted via 8 parallel shards in 20 min (**301 eps/hr**), 39,992 frames / 290 MB, decode **529 frames/s** shuffled, params 100 rows. On NFS (`datasets/hearth-lift-cup-100ep`) + Mac. Cost ≈ $3/1k episodes. DATASET.md finalized; WEEK3.md written; tag `v0.3-week3`.

**W4 Day 1 (failure injection):** `GraspCfg.fail_frac` + 3 modes in the controller, sampled per episode, params in PARAMS. 24-ep pilot @ 0.5: none 15/15 ok, early_release 3/3 fail (release window always beats the 60-step success latch by construction), offset_grasp 1/2, shallow_descend 2/4 — near-misses that sometimes succeed = realistic. **25% actual failure rate → use fail_frac 0.4 for ~20–27%.** Frame-strip QA (my eyes): drops/misses/shallow stops all physically plausible; .rrd exports for user re-check. One DESCEND timeout = offset gripper meeting the table (realistic).

**W4 Day 2 (parallel conversion):** `hearth/data/convert_parallel.py` — see investigation entry below. Corrupt-episode skip + params reindexing (`episode_index` = dataset position, `source_episode_index` = recording identity).

**5k production run** launched with `fail_frac 0.4` (5k not 10k: intermediates 785 GB fit the 1.3 TB local disk without batch-delete machinery; 10k top-up is a proven-orchestrator exercise for daylight).

### 2026-07-14 (overnight) — Conversion-throughput investigation (feeds week-4 §1.2/§1.3)

Question: single-process stage-2 conversion runs ~55–60 eps/hr — generation is 1,300. What's the lever for 10k?

Measured (10-ep intermediates, local disk, A10 box, 30 vCPU):
- **streaming_encoding=True: ~40 eps/hr — WORSE** (single encoder thread per cam, ~1.2 cores total). Killed.
- **h264_nvenc (GPU encode): no speedup** (~52 eps/hr) — proves **encoding was never the bottleneck**; the time is per-episode stats + arrow map + PNG staging (process runs ~0.7–2 cores). NVENC also visibly softer at 256² (PSNR 36.5 dB vs SVT-AV1's 41.3, marble texture smears; QA frames compared side-by-side) and 20× smaller files. **Decision: keep libsvtav1.**
- image_writer_processes/threads (async staging): no material change — staging isn't the wall either.
- **The lever: episode-level parallelism.** lerobot 0.4.4 ships an official `aggregate_datasets` (multi-dataset merge). New `hearth/data/convert_parallel.py`: N converter shards on contiguous episode ranges → aggregate → params.parquet rebuilt with global indices (a skipped/corrupt episode shifts indices, so params are numbered by dataset position; `source_episode_index` keeps run identity; converter now skips corrupt episodes instead of dying).
- First full-scale validation = the week-3 100-ep set itself (8 workers): result in the Day-4 entry below.

Ops note: foreground command cap is 10 min — long benches go to background tasks (one bench got SIGTERM'd at 10:00 and read as "slow" until rerun properly).

### 2026-07-14 — Week 3 Day 2 ✅ (EpisodeRecorder + --record; alignment PROVEN; 10-ep dataset)

**Code:** `hearth/data/recorder.py` (stage-1 EpisodeRecorder: per-env RAM buffers → npz per episode + episodes.jsonl manifest + meta.json; stale-frame stats per episode), `hearth/data/convert_to_lerobot.py` (stage 2, lerobot env: npz → LeRobotDataset v3 + `params.parquet` sidecar with every randomization param promoted to a filterable column), `hearth/data/check_alignment.py` (obs/action alignment witnesses), `run_grasp.py --record <dir>` (+ `--record_depth`).

**Two real bugs found by the alignment check (both fixed):**
1. The pre-loop dummy action had gripper=0.0 → the binary action term read it as CLOSE, so each env's first episode opened with a one-step gripper twitch. Dummy now commands open (+1).
2. The first *applied* action of every new episode was computed from the previous episode's stale HOLD state (closed gripper, old lift target) — the done-handling ran after `controller.compute`. Loop reordered: flush + reset BEFORE compute; post-reset obs now pairs with a fresh HOME action and belongs to the next episode, per the recorder's alignment contract.

**Alignment proof (plan's scariest exit criterion):** two witnesses on real episodes —
- gripper causality: close command at step t, finger gap first drops at t+1 (traced, asserted);
- HOME echo: during HOME the action target echoes the same-step EE pos *exactly* (err 0.0), while a ±1-step shift would show ~1.2e-2 m (the arm drifts ~1 cm/step in HOME — see below). Off-by-one is ruled out quantitatively.

**HOME drift (documented curiosity, not a bug):** during HOME the controller holds "current pose" — a moving target — and the ee_frame offset (0.1034) vs IK body offset (0.107) mismatch gives a persistent pull; net ~1 cm/step glide until PRE_GRASP overrides it. Faithfully recorded, consistent obs↔action, and it's what makes the HOME-echo witness sharp. HOME/settle frames are included in episodes (policy should learn stillness too).

**Numbers:**
- Intermediates: **157 MB/ep** (2×256² RGB uncompressed npz, ~400 frames); +**104 MB/ep** if `--record_depth` (float16, 2 cams) → §1.2 depth decision confirmed: **(c) RGB-only for the demo dataset**, capture path kept working.
- Converted dataset: **~87 MB / 10 eps** (~45:1 vs intermediates; SVT-AV1).
- Throughput with recording: 583 eps/hr @ 4 envs wall-clock incl. boot (vs 1,300 @ 8 envs without recording — clean comparison comes with the Day-4 100-ep run at 8 envs).
- 10-ep run: 9/10 success — the natural failure is kept (failures are data).
- Loader check on NFS dataset: 10 eps / 3,996 frames, img CHW float32 [0.09, 0.99], state (16,), action (8,), params 10 rows ✓.

**Ops gotchas re-learned:** (1) pgrep/pkill self-match — a watcher loop `while pgrep -f <pattern>` matches ITSELF (ops-notes bracket trick applies to watchers too; cost 25 min of phantom "still running"); (2) lerobot conversion stages PNGs before encoding — pointing `--out` at NFS made 10 eps take ~15 min vs ~3 min for 4 eps on local disk → **week-4 rule: convert on local disk, move the finished dataset to NFS** (or try lerobot 0.4.4 `streaming_encoding=True`).

### 2026-07-13/14 — Week 3 Day 1 ✅ (lerobot install + API spike; TWO-STAGE decided)

**Install decision — two-stage pipeline, by necessity** (details in environment.md): one-stage is impossible on two axes. `isaaclab` pins `numpy<2` + `gymnasium==1.2.1`; `lerobot` 0.4.4 (v3 format) needs numpy≥2, and *every* lerobot version conflicts on gymnasium (0.4.4 wants <1.0). With numpy constrained, pip silently backtracked to lerobot **0.3.3** (obsolete v2 format!) and downgraded gymnasium under isaaclab — caught it, rolled the `hearth` env back to an exact freeze snapshot (`ENV_RESTORED_EXACT`, isaaclab import verified). New env `lerobot` on NFS: py3.11, lerobot 0.4.4, torch 2.10, numpy 2.2.6. Sim env and dataset-writer env never share a process.

**Spike ✅ (`hearth/scripts/lerobot_spike.py`, runs in the `lerobot` env):** 2 synthetic episodes → v3 layout on disk (chunked parquet + `meta/episodes` + MP4) → loads back with correct shapes → video decodes → **params sidecar round-trips**. Findings that shape Day 2:

- **`dataset.finalize()` is mandatory** after the last `save_episode()`: episode metadata is buffered (default `metadata_buffer_size=10`) and parquet writers stay open. Without it the dataset looks incomplete and the loader silently falls back to a HuggingFace Hub fetch → confusing 401. (Cost an hour: post-mortem the files looked fine because process-exit destructors had flushed them.)
- **`save_episode()` takes no custom columns** → PARAMS + success ship as **`params.parquet` sidecar** keyed by `episode_index` (the plan's §1.2 fallback, now confirmed as the design).
- Loader returns images as **CHW float32** (not HWC uint8) — remember for Day-3 dtype/range checks.
- v3 default codec is **SVT-AV1** (not h264); fine per plan (follow LeRobot conventions), note for the decode-throughput measurement on Day 4.
- Env-ops gotcha: a pip install interrupted mid-flight on NFS leaves corrupted packages with misleading errors (`unknown location`, missing attrs). Don't repair package-by-package — nuke and recreate the env (wheel cache makes it fast). The half-broken `lerobot` env this session inherited came from exactly that.

Day-1 exit criterion met: spike dataset creates + loads via `LeRobotDataset(...)` with correctly-shaped tensors. Next: Day 2 — `EpisodeRecorder` + `--record` (obs/action alignment + stale-frame check + depth decision).

### 2026-07-11 — Week 2 Day 5 ✅ → WEEK 2 DONE (a week ahead of plan)

WEEK2.md written; exit checklist all green (grid, 95% gate, PARAMS recording, cameras+throughput, RandomizationCfg single-source). Awaiting user: commit + tag `v0.2-week2`.

Late addition: `videos/week2/week2-six-grasps-randomized.mp4` — 6/6 randomized grasps, 48 s 720p. Gotcha for `--video` runs: the wrapper records the *viewport* camera, and wider env_spacing had left it framing a speck in a grid-void; `run_grasp.py` now sets `viewer.eye/lookat` to frame env_0 when recording.

**RoboCasa365 study (differentiation, feeds week-6 positioning):** ICLR 2026, UT Austin + NVIDIA. 365 tasks / 60 activities, 2,500 kitchen scenes, 612 h human + 1,615 h synthetic demos. It's a *benchmark* on MuJoCo/robosuite — free, huge, breadth-first. Our positioning against it: (1) **photorealistic RTX rendering** (their MuJoCo visuals are the known weak point — this was already our platform-choice dealbreaker in simulator-comparison.md); (2) **recorded, filterable randomization params per episode** (they don't expose this); (3) **bespoke data generation** — a customer's own scene/object/task on request vs. a fixed benchmark; (4) LeRobot-v3-native delivery. Also an opportunity, not just a competitor: month-2 external-benchmark plan (per master plan) can evaluate policies trained on OUR data against RoboCasa365 tasks.
Sources: [arXiv:2603.04356](https://arxiv.org/abs/2603.04356), [robocasa.ai](https://robocasa.ai/).

**LeRobot schema pre-check (week-3 readiness):** current format is **LeRobotDataset v3.0** — chunked storage: `data/chunk-*/file_*.parquet` (many episodes per shard), `videos/chunk-*/CAMERA/file_*.mp4` (chunked MP4 per camera — exactly the ABC-paper decode-friendly pattern), `meta/episodes/*.parquet` (unified metadata, no scattered JSONs). Feature keys: `observation.state`, `action`, `observation.images.<cam>`. Week-3 decision: **write through the `lerobot` library's dataset-creation API, don't hand-roll the layout** — conventions (fps, codecs, chunking) come free and stay loader-compatible. Our PARAMS dict → per-episode metadata columns (verify custom-column support in week 3; fallback = sidecar parquet keyed by episode_index).
Sources: [LeRobotDataset v3.0 docs](https://huggingface.co/docs/lerobot/lerobot-dataset-v3), [HF blog: datasets v3](https://huggingface.co/blog/lerobot-datasets-v3).

### 2026-07-11 — Week 2 Day 4 ✅ (recordable params + grid + THE ASSET SWAP)

- **Per-episode param recording works end-to-end**: every episode emits a `PARAMS {...}` JSON line — cup color/scale/mass/friction/pose/yaw, table texture filename, light intensity/temp/position, both camera poses. Our-term samples + PhysX readback (ground truth over sampler trust).
- Replaced both Replicator visual terms with own recordable ones (`randomize_cup_color`: per-env UsdPreviewSurface bind — tint-multiply on the red YCB albedo made every recorded color render dark red, i.e. recorded ≠ rendered; `randomize_table_texture`: explicit OmniPBR-MDL material bind, world-projected UVs, records filename). Replicator dependency gone.
- **Asset swap: YCB 025_mug → SM_Mug_A2.** Diagnostic showed the YCB scan settles at a deterministic ~35° handle-lean (up_alignment 0.817 on 28/30 settles) — scanned domed bottom; collider-quality tuning (64 hulls, shrink wrap) didn't fix it. The authored SM mug: **10/10 upright, alignment 1.000**. Scale recalibrated (body 9.2 cm @ 1.0): range (0.55, 0.72), spawner default 0.65. `build_cup_asset.py` now takes `--mug` / `--yup`.
- Bonus: DESCEND stalls 7 → **1** per 20 episodes (clean authored geometry).
- **Gate: 19/20 (95%) under FULL randomization.** Grid: `media/week2-grid.png` — 9 upright colored mugs, 7 table materials, varied light. Week-2 exit criteria all met except WEEK2.md/tag (day 5).

### 2026-07-11 — Week 2 Day 3 ✅ (cameras + the sideways-mug catch)

- 2 `TiledCamera`s (front-diagonal, side), RGB + depth, 256×256, per-reset pose jitter (±3 cm/±3°, custom `randomize_camera_pose` term). `HEARTH_CAMERAS=0/1/2` env var for ablations. Sample frames verified by eye.
- **Camera-hygiene catches (before any dataset!):** (a) command-manager goal markers (`debug_vis=True` inherited from library task) were rendering into frames — RGB arrow gizmos in every image; now off. (b) env_spacing 2.5→4.0 to keep neighbor envs mostly out of frame.
- **THE catch: the YCB mug had been lying on its side since Day 3 of week 1.** YCB assets are Y-up; our Z-up wrapper never rotated it. Invisible at livestream distance, same resting height as upright (~3 cm), and top-down grasps lift a sideways cylinder fine — only the camera close-ups exposed it. Fixed in `build_cup_asset.py` (+90° about X, asset rebuilt). All prior success numbers were for a *sideways* mug.
- Upright-mug regression: spawn z 0.055→0.04 + restitution ≤0.05 (taller drops tipped ~25% of landings; now ~1 in 8 — logged as accepted failure-mode diversity). **Gate: 16/20 (80%)** upright, full randomization. DESCEND stalls ~35% (handle at bad yaws, known).
- **Throughput (8 envs, 10 eps, incl ~25 s startup):** 0 cams 39 s · 1 cam 47 s · 2 cams 53 s (+35%). Steady-state ≈ **1,300 eps/hr @ 8 envs with 2 cams** → 10k episodes ≲ 8 hrs ≈ $6 GPU. Week-4 headline number.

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

## 2026-07-18 overnight autonomous session — plan-1A step 9 + plan-A2 (Claude)

Gates: top-down regression **20/20**; side grasp 0% → **85%** (two fixes: pure-horizontal approach at body height unreachable → 40° front-hemisphere pitch; `side_grasp_z` 0.045 → 0.010 — **SM_Mug_A2 root = mug CENTER**, fingers closed above the rim; caught via frame-strip debug of recorded npz). Mixed 60-ep run v1 27%/68% audit-rejection → v2 **53% overall, top-down clean 25/26, 0% audit rejection, 310 eps/hr** end-to-end with `--audit require`.

Debug trail (each cost real time, don't re-learn):
- `apt-get update` FIRST on fresh instances — stale lists 404 on the graphics libs.
- Plain gate runs need `--enable_cameras` (only `--video/--record` auto-set it).
- **HOME-echo audit witness false-rejected 40/60 speed-jittered episodes** — capped first command never "jumps" >2 cm; witness now uses recorded `controller_state` extras for the exact HOME window.
- `approach_speed_mps` must exceed the arm's natural ~1.8 m/s peak (1.2 slow-motioned everything into timeouts); side episodes also get a 0.85 speed-scale floor (slow+side starved the 8 s budget — 3/10 vs 3/5 clean success).
- All-rejected converter shards: empty LeRobot dataset → verification load falls back to HuggingFace Hub → crash. `EMPTY_SHARD` marker + parallel-converter exclusion.
- NFS `shutil.rmtree` races with `.nfs` silly-renames → `ignore_errors=True`.
- **`simulation_app.close()` hangs headless** (py-spy: spins in the on-stop render handler) — this masqueraded as "gauntlet_sim hangs" for three debugging rounds; every run had actually FINISHED and written its results. Fix: `os._exit(0)` after work. Keep `timeout` wrappers on all Isaac invocations.
- GroundPlaneCfg references a remote S3 USD — use a local cuboid slab in ad-hoc scenes.
- Side-lying cups ROLL at 3–7 cm/s (plan-1's "characteristic failure") — sim gauntlet rejects only explosive physics (>0.5 m/s), records `side_settled`.

Cup registry: **300 pass / 322 sampled (93%), 49 MB, ~22 s/cup** (CoACD t=0.12 light-MCTS ≈ 10 s + retry for concave). Pilot found: concave hulls bloat volume (adaptive re-decompose), handleless cups need the rim-width cap. Sim gauntlet: first 80/80 pass upright PERFECT (0 drift/tilt) — **usd-core-authored physics needs no Kit fallback**. Objaverse: 15 CC-BY mugs (licenses recorded) in `assets/cups_eval`, 54 MB fetched, cache cleared.

5k-set audit: **139/5000 (2.78%) label flags** = the documented early-release caveat, found independently by the audit. Writeup number.

## 2026-07-18/19 — milestone-4 righting dataset session (Claude, autonomous)

**Shipped `hearth-right-cup-5k`**: 4,892 eps / 2.9M frames / 57.6% success / 8 kitchens / full outcome taxonomy / handled 41% vs handleless 80%. Verification: per-batch stage-1 audits (2.0% rejection enforced) → stage-2 audit 4,892/4,892 clean → packet scan exact (5,815,514 = 2× frames). Card: DATASET-RIGHT-CUP.md.

Debug trail:
- **Kit traps SIGTERM into a hanging shutdown** → `timeout` without `-k` left a batch-recorder zombie burning the GPU 4.4 h at 100% CPU / 0% GPU (the close-hang signature again). Driver now uses `timeout -k 60` + rc-124 manifest check (complete-but-hung batches accepted — fired correctly on batch 5).
- Conversion of 12 s episodes runs ~13 eps/hr/worker (PNG dump + stats dominate, not encoding) — the driver's serialized convert-behind-record design would have stretched to 38 h; restructured mid-run into record-only driver + separate 26-worker conversion chain (~330 eps/hr, cores saturated).
- An approved-but-interrupted recovery command killed the conversion-chain tmux as collateral (batch-5 redo, ~2 h). Chain v2 skips completed batches (idempotent restarts).
- Stage-2 C5 label heuristics are grasp-specific → 2,816 false warns on righting successes; audit_dataset now task-gates C5 via meta/tasks.parquet (mirrors the intermediates-audit gating).
- `bc` not on Lambda images — awk for shell sums.
- **MultiUsd asset choice binds per env at STARTUP** → 8 envs × 8 batches = 59 distinct cups, not 300. Same class as the HDRI per-run axis. Card documents it; fix = smaller batches or per-reset swap.

Instance: booted 08:30Z Jul 18, terminated via API 07:1xZ Jul 19 ≈ 22.7 h × $1.29 ≈ **$29.3** (clean path would have been ~$19; the delta = zombie 4.4 h idle + conversion redo ~2 h + tail). Termination verified through the API (status `terminating`). Caches + logs archived to instance-state.

## 2026-07-21 — Part B (pouring) feasibility spike (Claude, ~1.5h instance)

**Feasibility: YES, PhysX PBD fluids are viable in our Isaac 5.1 install.** Reference files (gold — read these first next session):
- `omni.physx/scripts/particleUtils.py` — the high-level fluid API. Key fns: `add_physx_particle_system`, `add_pbd_particle_material` + `AddPBDMaterialWater`/`AddPBDMaterialViscous`, `create_particles_grid`, `add_physx_particleset_points`, and rendering helpers `add_physx_particle_isosurface`/`_smoothing`/`_anisotropy`. Maps 1:1 to plan-1 Part B.
- `omni.physx.demos/scenes/ParticleSamplerDemo.py` + `ParticleDemoBaseDemo.py` — working container-catches-fluid reference. Uses `demo.setup_physics_scene` + `get_demo_room` for the scene, `create_particle_box_collider` for the catch basin.

**Established this session** (spike: `hearth/scripts/fluid_sandbox.py`, WIP):
- Particles simulate as a coherent fluid (self-collision holds them as a blob) — confirmed with isaacsim.core.api SimulationContext.
- Rendering works via Replicator (`rep.create.camera` + render_product + rgb annotator). Framing still needs a proper camera helper (renders came out mis-framed on the tiny 5cm scene).
- **Fabric gotcha**: PhysX writes particle positions to Fabric, not USD. `carb` settings `/physics/updateToUsd` + `/physics/updateParticlesToUsd` = True forces write-back so numpy readback AND the USD renderer see live positions.
- Offsets are unit-sensitive (meters): `particle_contact_offset ~0.006`, `fluid_rest_offset = 0.99*0.6*contact`, grid spacing `2*fluid_rest`. Water/viscous material fns scale surface_tension/viscosity by metersPerUnit internally.
- Cheap: ~1000 particles ran at interactive rates on the A10.

**OPEN (the "fluids fight back" wall, as plan-1 predicted):** scene-wiring integration. Could not yet get particles to *simultaneously* simulate, collide with static container walls, and write back — under one sim context:
- isaacsim.core.api SimulationContext: particles fall under gravity but pass straight through ALL static/kinematic colliders (ground, box basin) even at 1 m/s from 2cm up — so it's NOT tunneling, particle-vs-static collision simply isn't registering. Tried: thick walls, matched contact/rest offsets, CCD, non_particle_collision_enabled, kinematic rigid bodies — none caught them.
- isaaclab.sim SimulationContext (repo's proven pattern): particles frozen at init (don't move) — sim-owner path mismatch (`/physicsScene`) or writeback override.
- **Next**: replicate the demo's EXACT scene construction (`demo.setup_physics_scene` — study what scene/collision-group setup it does that ours lacks) rather than hand-rolling. This is methodical source-study, not live iteration. THEN build the fluid module + pour task.

Instance terminated via API after the spike (idle-billing during Mac-side study is waste; resume when ready to iterate the fluid scene).

## 2026-07-21 (session 2) — Part B M1 fluid collision CRACKED (Claude)

**The blocker is solved.** Particle fluid now falls, collides with the container, pools, and stays (stable step 30→140). Root cause was NOT fabric/offsets/units/collider-type (all ruled out across ~10 runs) — it was **isaacsim.core.api `SimulationContext`**: its `reset()`/`step()` does NOT wire particle↔collider collision into the PhysX SDK, so particles simulated (fell, self-cohered) but ignored every collider.

**The fix (recipe that works), in `hearth/scripts/fluid_sandbox.py`:**
1. Step physics via the LOW-LEVEL interface, not SimulationContext:
   `physx_sim = omni.physx.get_physx_simulation_interface()`; `physx_sim.attach_stage(get_stage_id())`; loop `physx_sim.simulate(dt, t)` + `physx_sim.fetch_results()`; `simulation_app.update()` to drive rendering between steps. (This is exactly how omni.physxtests `PhysicsBaseTestCase.step()` does it.)
2. Disable `omni.physx.fabric` extension (`set_extension_enabled_immediate(..., False)`) so particle positions write to USD (renderer + numpy readback see live state).
3. Scene: `PhysxSceneAPI` with `EnableGPUDynamics=True`, `BroadphaseType=GPU`, `SolverType=TGS`, `EnableExternalForcesEveryIteration=True`, `GpuMaxParticleContacts=2**20`.
4. Ground/colliders: `physicsUtils.add_ground_plane` (UsdPhysics.Plane) works; plain static Cube colliders (`UsdPhysics.CollisionAPI`) also collide once the stepping is right.
5. Units: **cm** (`metersPerUnit=0.01`, `--units_per_m 100`) — the PBD solver's tuned regime; gravity `9.81*U`, velocities/offsets ×U. (Meters may work now too with the stepping fix — untested; the fix was the stepping, not units.)

**Remaining M1 (tuning, NOT blockers):** particles are coarse (contact 0.8cm ≈ 16% of a 5cm basin → chunky) — reduce contact_offset for finer fluid; add `add_physx_particle_isosurface`/smoothing for a liquid surface (currently discrete spheres); use an OPEN cup container (registry cup) so fluid is visible + test pooling in the cavity; tilt source→target to pour. Then M2 (robot).

Instance a8a9427... booted then terminated via API after the breakthrough (~1.5h). Fill sized to sit inside the container confirmed (grid 5 = 125 particles pool inside the basin, only 1-2 rim strays).
