# Running Log

Decisions, links, learnings, and cloud spend tracking. Newest entries at the top.

## Cloud spend log

| Date | Provider | Instance | Hours | Cost | Notes |
|------|----------|----------|-------|------|-------|
| 2026-07-21 | Lambda | A10 24GB @ **$1.29/hr** | ~2.0 | ~$2.60 | Part B session 3: M1 PASSED (pour cup→cup) + 24-run param sweep + 39-cup gauntlet + robot/fluid probes + cost measurement. Terminated via API ✅ **NOTE: Lambda A10 is now $1.29/h, not $0.75 — update budget assumptions.** |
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

## 2026-07-21 (session 3) — M1 tuning: fine fluid + registry cup + pour (Claude)

Instance 165.1.72.152 (A10, us-west-1, user-launched). **NOTE: Lambda A10 is now $1.29/h, not the $0.75 recorded elsewhere in these docs.** Baseline re-verified first: the session-2 recipe reproduced exactly on a fresh box (27 particles, stable step 25→125).

**Fine particles tunnel thin walls — and the failure signature identifies itself.** Dropping `contact_offset` 0.008→0.003 (27→416 particles) leaked 42 particles through the basin's 1 cm floor. They punched through in the first 25 steps and the count then froze *exactly* at 42 for the rest of the run: a one-time tunneling event, not progressive seepage through a bad offset. Arithmetic confirms it — a 2 cm fall reaches ~63 cm/s = **1.05 cm of travel per 1/60 s step against a 0.3 cm contact offset**. The old coarse 0.8 cm offset was marginally larger than per-step travel, which is the only reason it never showed.
Two fixes, both needed for pouring (fluid falls further, ~140 cm/s):
1. `--substeps 4` (dt → 1/240) so per-step travel (~0.26 cm) stays under the contact offset.
2. **`--collider_contact`: decouple the container's collision margin from particle size.** Shrinking particles for looks was silently shrinking the walls' margin. Fine fluid, fat walls. After both: `spilled=0`, 416/416 contained.

**Registry cups hold fluid (M1 gate PASSED).** 1,864 particles, ~1,700 stable in the cavity from step 25→175, finite throughout. Cups need particle-scale contact/rest offsets pushed onto their 13 `Collisions/piece_*` hulls; the CollisionAPI itself is already there.

**Three self-inflicted bugs worth remembering (all cost a run each):**
- **Wrong asset path.** Cups live at `/lambda/nfs/hearth/assets/cups/`, NOT `repo/assets/`. A cup USD that fails to load composes to an *empty reference* and yields a silently fluid-transparent container — the fluid just falls through and nothing warns you. `make_cup_container` now raises if it finds no collidable mesh. **A USD reference failing is not an error by default; check it.**
- **`strings` cannot prove a USD schema absent.** A `strings`-based scan "found" that all 300 registry cups lacked `PhysicsCollisionAPI`; the real (Kit-loaded) prim dump shows every cup has it on all 13 pieces. Crate files store tokens in a compressed table. **Retracted — the registry is healthy.** Use `hearth/scripts/inspect_cup_usd.py` (added this session) for schema questions.
- **`XformCommonAPI.SetPivot` pivot is in LOCAL PRE-SCALE space.** Ops compose as `T·P·R·S·P⁻¹`, so `P⁻¹` applies before the scale. Passing a pivot in stage cm (12.19) to a cup scaled ×100 threw the source cup ~12 m below the scene; the fluid poured into empty air. Replaced with explicit rim tracking: `translate = rim_target − R_y(θ)·(0,0,H)`, which drives the rim along its arc and solves the body from it — unambiguous, and the same math M2's controller needs.

**Camera framing was never fixed from the first spike, and the numbers hide it.** A Replicator camera is ~41° FOV; at the old fixed 17 cm standoff a 12 cm cup subtends ~39°, so every frame was pure cup wall. Worse, **cups are opaque — a low side view can never show the liquid inside**, so elevation matters as much as distance. Framing is now auto-computed from scene extent with `--cam_elev` (default 0.9× distance, looking down over the rim). Always look at the frames: B3/C3 produced identical, healthy-looking numbers while rendering nothing usable.

Isosurface/smoothing/anisotropy apply their API **to the particle system prim itself** (not a child path), and are render-only — physics numbers are bit-identical with and without, which is the expected result, not a bug.

**Initial-overlap spill:** registry cups have a convex bulge, so a straight-bore cylindrical fill overlaps the wall and PhysX ejects those particles on step 0 (23/1864). `--fill_radius_frac 0.85` → `spilled=0`.

### Stepper A/B — the pour env must own its stepping (2026-07-21 session 3)

Re-tested `isaacsim.core` SimulationContext against the low-level PhysX interface on an identical scene (`fluid_sandbox.py --stepper {physx,simcontext}`), because session 2's conclusion was reached amid several confounds and today several confident conclusions were overturned. **Session 2 was right, and the pour env cannot use the standard Isaac Lab step loop.**

- `--stepper physx`: fluid settles, z range 3.148 -> 2.229 over 100 steps.
- `--stepper simcontext`: particles **completely frozen** — z range byte-identical at steps 0, 40 and 80. Note the signature differs from session 2's "falls through colliders"; the common result is that particles are not simulated.

**The trap worth remembering:** the frozen run reported `transfer_frac: 1.0`. Every particle was still sitting in its spawn position inside the source cup, and the in-target metric happily called that a perfect pour. A success metric that cannot distinguish "worked" from "never ran" is the single most repeated failure mode of this session (see also: identical B3/C3 numbers with unusable renders; --pour missing yet numbers looking like a healthy static run).

**Consequence for M2 (step 3):** `pour_cup_env_cfg` cannot rely on ManagerBasedEnv's `sim.step()`. The env must drive `omni.physx.get_physx_simulation_interface()` itself (attach_stage + simulate + fetch_results) with fabric disabled, and Isaac Lab's managers used for scene/events/observations only. This is the plan's documented top risk, now confirmed rather than suspected.

### Pour parameter sweep — 24 runs, 4 cups x tilt {90,110,130} x ramp {60,120}

| transfer % | cup_0000 | cup_0007 | cup_0042 | cup_0113 |
|---|---|---|---|---|
| 90d ramp60 | 15.2 | 34.1 | 1.8 | 50.8 |
| 90d ramp120 | 8.8 | 31.8 | 0.0 | 46.3 |
| 110d ramp60 | 97.3 | 88.2 | 68.4 | 99.4 |
| 110d ramp120 | 97.1 | 86.0 | 67.5 | 99.4 |
| 130d ramp60 | 97.3 | 93.9 | 67.4 | 99.4 |
| 130d ramp120 | 97.3 | 93.5 | 67.7 | 99.4 |

- **Tilt angle is a cliff, not a gradient.** 90 -> 110 deg moves cup_0042 from 1.8% to 68% and cup_0000 from 15% to 97%; above 110 it is flat. At 90 deg the cup is merely horizontal and the liquid pools against the lower wall. Controller default `tilt_deg = 120` sits safely past the cliff.
- **Ramp speed barely matters** (1-3 points, within noise). An earlier read of the partial data called faster tilts clearly better; the full grid does not support that. Good randomization axis precisely because it does not dominate the outcome.
- **cup_0042 ceilings at ~68% at every angle** — its geometry retains liquid. This is the evidence behind `poured_frac = 0.60`: an 0.80 bar would fail such cups for reasons no robot can affect.
- **Max spill across all 24 runs: 0.21%.** Fixed-cup pours essentially never spill, so M2's spill-based failure modes must come from robot error, not from the fluid.

### Units + timestep convergence — an IMPORTANT caveat on the pour numbers (session 3)

**Meters work.** `--units_per_m 1` pours fine (94.5% transfer). The cm requirement recorded in session 2 was never fundamental — the fix was always the STEPPING. This unblocks M2 materially: the pour env can stay in Isaac Lab's native metre world with the stock Franka assets, instead of scaling a robot into a cm stage.

**But the pour result does not converge under timestep refinement.** Same scene, same tilt, only `--substeps` varied:

| substeps | cm transfer / spill | metres transfer / spill |
|---|---|---|
| 4  | 97.3% / **0.0%**  | 94.5% / 2.7%  |
| 8  | 95.7% / 1.8%      | 76.8% / 20.4% |
| 16 | 79.5% / **17.9%** | 69.9% / 26.8% |

Both unit systems degrade the same way, so this is the **timestep, not the units** (metres is simply more dt-sensitive). A converging simulation should approach a fixed answer as dt shrinks; this drifts monotonically toward more spill. That is characteristic of PBD: it is constraint projection, not a converging discretisation, so behaviour is governed by solver-iterations-per-unit-time. Coarse dt over-damps the fluid; fine dt is livelier and splashier.

**Consequences — do not overclaim:**
1. **The "0 spilled" M1 headline is a property of `substeps=4`, not a physical fact.** Quote it as "no spill at our fixed solver settings", never as "pouring does not spill".
2. `(substeps, solver_position_iterations, contact_offset)` are part of the TASK DEFINITION and must be pinned and stated on the dataset card. Changing them silently changes the labels.
3. Spill-based outcomes (`spilled`, `missed_target`) are the most solver-sensitive labels we will ship. `poured`/`underfilled` are far more robust — transfer stays 70-97% across the whole matrix while spill moves 0-27%.
4. Before M3, decide the pinned config deliberately (M2 should sanity-check the chosen dt against a couple of real robot pours) rather than inheriting `substeps=4` because it happened to look cleanest.

### Robot + fluid in one scene: INCOMPATIBLE in this install (session 3) — M2 needs an architecture decision

`hearth/scripts/robot_fluid_probe.py` tests a Franka (Isaac Lab `Articulation`) and a PBD fluid in one scene. **Result: you can have one or the other, not both.**

| setup | robot | fluid |
|---|---|---|
| low-level stepping, no SimulationContext (**control**) | n/a | **moves** (dz 0.26) |
| `SimulationContext` owns the stage, `sim.step()` | moves (joint delta 2.94) | **frozen** (dz 0.0000) |
| ditto + fabric ON, particles read back via Fabric | moves | frozen |
| ditto + Isaac Lab configured natively for particles (`use_fabric=False`, `PhysxCfg.gpu_max_particle_contacts`) | moves | frozen |
| `attach_stage()` AFTER `sim.reset()` | views die: "Failed to get DOF positions from backend" | (n/a) |
| `attach_stage()` BEFORE `sim.reset()` (views survive) + low-level stepping | moves | frozen |

**The control matters**: the same probe scene's fluid DOES simulate under the pure low-level path, so these verdicts are about the stepping, not a broken scene. (I nearly reported the negative result without running that control — three "INCOMPATIBLE" verdicts would have been worthless.)

Mechanisms ruled out by direct inspection, not assumption: fabric on/off; sim-owner path mismatch (both scenes verified); GPU dynamics / broadphase / solver (**verified identical**: `gpu_dynamics=True broadphase=GPU solver=TGS` in both the working and frozen modes); USD write-back carb settings (verified `True` after reset); attach ordering. **Merely initialising a SimulationContext stops the particle solver.**

**Two candidate architectures for M2 — needs a human decision:**
- **(A) Custom stepping, no Isaac Lab `Articulation`.** Drive the Franka through USD joint drives + our own IK, stepping low-level. Keeps one scene and true two-way coupling, but abandons Isaac Lab's articulation/IK/manager machinery, and the repo convention that randomisation flows through the event manager.
- **(B) Two-pass, one-way coupling.** Pass 1: the robot pours an EMPTY cup in the normal Isaac Lab pipeline (event manager, recorder, all conventions intact) and we record cup poses + joint states. Pass 2: replay those poses as kinematic cups in the proven fluid scene, with the robot posed kinematically for the visuals, and render there. Cheaper than it sounds (the M1 sandbox already animates kinematic cups), and liquid mass is small next to cup+gripper so one-way coupling is defensible. Costs: ~2x sim, and the liquid cannot perturb the robot.

**Per-episode fluid cost** (400 steps, cup_0000, substeps 4, pour 120 deg):

| config | particles | sim seconds | steps/s |
|---|---|---|---|
| fill 0.02 iso | 820 | 14.3 | 27.9 |
| fill 0.02 noiso | 820 | 4.6 | 86.6 |
| fill 0.03 iso | 1312 | 14.5 | 27.6 |
| fill 0.04 iso | 1804 | 14.6 | 27.3 |

**Particle count is nearly free** (820 -> 1804 costs 2%); cost is fixed per-step overhead. **Isosurface is 3x** and is what makes the fluid read as liquid, so a visual dataset must pay it. ~14.5 s/episode of sim vs ~2.8 s for the lift task = ~5x, the good end of the plan's predicted 5-20x. Sizing for M3 should assume ~5x lift-task cost per episode plus Kit startup (~60 s, amortise by batching many cups per launch — the 40-cup gauntlet spent most of its wall time in startup).

### Prior art + a better hypothesis for the robot/fluid freeze (research, 2026-07-21, no GPU)

Researched after the six probes, and it reframes the problem:

1. **Isaac Lab does not officially support fluids.** Open proposal: **isaac-sim/IsaacLab#2004 "[Proposal] Cloth and Fluid Simulation API"** — cloth/fluid "isn't officially supported through the Isaac Lab API yet" although Isaac Sim itself has it. No confirmed workaround in the issue. So our incompatibility is a documented framework gap, not a config error we failed to find.
2. **PhysX one layer down DOES support it.** Omni Physics "Particles" dev guide: PBD particle sets "can interact with all other simulation objects **such as articulations**, and rigid/deformable bodies." The capability exists; Isaac Lab's wrapper is the obstacle.
3. **Existence proof to copy: OmniGibson / BEHAVIOR-1K** (built on Isaac Sim, NOT Isaac Lab) runs fluid particle systems together with robots. **Read `omnigibson/systems/micro_particle_system.py`** (StanfordVL/OmniGibson) — its fluid class uses native PhysX particle systems + isosurface rendering in a robot simulator.

**BEST UNTESTED HYPOTHESIS for the freeze — a separate particle fetch.** PhysX 5 docs (ParticleSystem) state particle results are ready only after **`PxScene::fetchResultsParticleSystem()`**, which is a DIFFERENT call from the rigid-body `fetchResults()`. Our loop calls only `fetch_results()`; `SimulationContext` presumably also never issues the particle-specific fetch. That would produce exactly the observed signature — robot advances, particle state never published, scene config identical in working and frozen modes — and it means the fluid may have been *simulating* all along in the frozen modes, with only the readback stale. **Next session: look for a particle fetch/results call on `omni.physx` interfaces (dir() the simulation interface) and try it after each step.** If this is it, both M2 architectures collapse into "just use Isaac Lab + one extra call".

Caveat on why the low-level path DOES work today: it may be that `attach_stage` + `simulate`/`fetch_results` publishes particles as a side effect, while the SimulationContext path does not. Untested.

**Related prior art for the writeup:** FluidLab (ICLR'23, Franka pouring/latte-art, but Taichi-MPM not Isaac); "Learning Particle Dynamics Subject to Rigid Body Manipulations Using GNNs" (closest dataset shape to ours: jug/cup/floor, 1200 sims x 415 steps); SimLiquid; PourIt! (liquid perception). Also PhysX issue #191 "Particle Systems - Dynamic Coupling" for two-way coupling limits.

### RESOLVED: Option A is viable — robot + fluid DO coexist (2026-07-21, instance 163.192.42.73)

**`OPTION_A_VIABLE`**: `robot_fluid_probe.py --mode usddrive` runs a Franka and a PBD fluid in ONE scene, simultaneously, with true two-way coupling:
- Franka referenced as plain USD, joints commanded via `UsdPhysics.DriveAPI` targets (7 revolute joints, force drive, stiffness 1e5 / damping 1e4)
- NO Isaac Lab `Articulation`, NO `SimulationContext`
- stepped with the proven low-level `attach_stage` + `simulate` + `fetch_results`
- result: fluid dz 0.2649 **and** hand link moved 0.3321 m in world space

**The incompatibility is specifically Isaac Lab's `Articulation`/`SimulationContext` layer, which is exactly what issue #2004 says is unsupported for fluids.** It is NOT a PhysX limitation — PhysX couples particles to articulations fine, as the docs claim.

**OmniGibson's recipe did NOT transfer.** Replicating their settings exactly (fabric ON, `enable_gpu_dynamics` via PhysicsContext, `/physics/updateToUsd=False` + `/physics/updateParticlesToUsd=True`, particle system bound to `get_current_physics_scene_prim()`) still froze the particles. They presumably depend on more of their own Simulator machinery (pre/post physics step callbacks, fabric hierarchy) than a settings copy captures. Nine configurations tested in total; only paths WITHOUT an initialised SimulationContext ever simulate particles.

**Three measurement bugs on the way to this result — the recurring theme of the whole session.** `PhysxJointStateAPI` (wrong schema name) -> `JointStateAPI` (returned nothing) -> hand-link world transform (worked). The first two reported `robot_moved=False`, i.e. a FALSE NEGATIVE that would have discarded a viable architecture. Also disproven along the way: a stale-USD-handle theory (prim re-fetched fresh each read: still frozen) and an app-update theory (`sim.step(render=True)` + `simulation_app.update()`: still frozen, though joint deltas shifted, proving the code path did change). **Whenever a probe says "X didn't happen", verify the instrument can detect X happening at all.**

**Open questions before M2 can be built on Option A:**
1. **IK.** PourController emits EE poses; DriveAPI takes JOINT targets. Isaac Lab's `DifferentialIKController` needs Jacobians from the physics views we no longer have. Need either an external IK (analytic Franka IK / pinocchio / ikpy) or a Jacobian source that works without Isaac Lab views. **This is the main remaining unknown.**
2. **Conventions.** Without a ManagerBasedEnv there is no event manager, which the repo conventions require for randomization. Either hand-roll randomization (documented deviation) or find a way to reuse the event-manager terms standalone.
3. Recorder is fine — `hearth/data` works off plain arrays.

### M2 FULLY UNBLOCKED: Option A works end-to-end, IK included (2026-07-21)

`robot_fluid_probe.py --mode tensors` → **`TENSORS_OK`** with `robot_moved=True fluid_moved=True`:

```
tensors: ArticulationRootAPI prims = ['/World/Robot']
tensors: articulation view OK — count=1 dofs=9
tensors: dof_positions (1, 9) max|q|=0.4366
tensors: JACOBIANS (1, 10, 6, 9) — IK is available
```

**THE ORDERING RULE (this was the whole trick): physics must be RUNNING before `omni.physics.tensors` views can bind.** Call `physx_sim.simulate()/fetch_results()` a few times FIRST, then `create_simulation_view("torch")` + `create_articulation_view(<ArticulationRootAPI prim path>)`. Creating the view before any step returns **None** (which surfaces later as the misleading `'NoneType' object has no attribute 'count'`). `SimulationContext.reset()` normally performs that start for you — which is exactly why the views appeared to depend on it.

**The resulting M2 stack (no Isaac Lab env, no SimulationContext):**
| need | solution |
|---|---|
| robot + fluid in one scene, two-way coupled | Franka as plain USD + `UsdPhysics.DriveAPI` joint targets, low-level stepping |
| joint states | `omni.physics.tensors` articulation view (`get_dof_positions`) |
| **IK** | `get_jacobians()` -> feed Isaac Lab's `DifferentialIKController`, which accepts a Jacobian as input |
| fluid | `hearth/tasks/pour_cup/fluid.py` (proven recipe) |
| state machine | `hearth/tasks/pour_cup/pour_controller.py` (dry-run verified) |
| success / outcome | `pour_success.py` + `classify_pour_episode` (calibrated, fixtures pass) |
| episode recording | `hearth/data` recorder — works off plain arrays, no env needed |

**Remaining deviation to agree with the user:** without a ManagerBasedEnv there is no event manager, and repo conventions say randomization must go through it. Options: hand-roll per-episode randomization in the runner (documented deviation on the dataset card), or write a thin adapter that reuses the existing event-term functions against our manual scene. Nothing else about the plan changes.

### M2 pour scene BUILT — robot + fluid pouring end-to-end (2026-07-21, instance 146.235.216.74)

`hearth/tasks/pour_cup/pour_scene.py` + `hearth/scripts/run_pour.py`. Franka + 2 registry cups + PBD fluid in ONE PhysX scene: low-level stepping, `omni.physics.tensors` for DOF state/Jacobians, Isaac Lab `DifferentialIKController` for IK (pure math, works with no env), `PourController` for the state machine.

**The maneuver works, verified by cup-pose logging (0 timeouts):**

| step | state | src pos | src tilt | gripper gap |
|---|---|---|---|---|
| 0 | HOME | (0.449, -0.119, 0.004) | 0.0 | 0.080 open |
| 100 | CLOSE | on table | 0.2 | 0.049 closing |
| 200 | TILT | (0.449, 0.019, 0.033) | 19 | 0.054 held |
| 300 | HOLD | (0.455, 0.057, 0.193) | 96 | 0.054 held |
| 500 | RETREAT | (0.448, -0.124, 0.004) | 0.0 | 0.080 released |

**Current gap: 17% transfer (93/552), need >=60%.** Achieved tilt saturates ~105-112 deg against the M1 sweep's **110 deg cliff**, and the TCP misses its commanded pose by ~11 cm at HOLD (pours from ~20 cm up instead of 3 cm above the rim). Diagnosis: differential-IK tracking lag while near wrist limits. Tuning in progress (slower `tilt_rate_dps`, longer hold).

**Verified conventions (kin_probe.py):** dofs [0:7]=arm, [7:9]=fingers; `panda_hand` = link 8 of 11; jacobians are (N,10,6,9) so **jacobian row = link_index - 1** (fixed base drops the root); `get_link_transforms` returns **XYZW** while Isaac Lab wants WXYZ; the tensor API wants its **index tensor on CPU** while data tensors are on GPU.

**Six silent bugs found building this — every one produced plausible-looking behaviour:**
1. **Unscaled registry cups are physically ungraspable.** The Franka gripper opens 8 cm; cup_0000 is 8.2 cm across at the base. The robot shoved cups across the table instead of grasping. Fix: `cup_scale = 0.65`, matching the lift task's 0.55-0.72. **Our own week-2 note already recorded "cup scale capped at 0.82 — gripper-width collision"; I failed to apply an existing finding.**
2. **Held-cup feedback loop.** LIFT/TRANSPORT/TILT targets computed from the LIVE cup pose chase the cup being carried (LIFT ran away to z=0.75, TRANSPORT swung to x=-0.49). Fix: freeze cup root + grasp point at CLOSE (`home_src`/`home_pos`) and use them once `state > CLOSE`. Same class as the REPLACE bug caught in the dry run.
3. **`in_target` against a FIXED origin** silently reads 0 the moment the dynamic target cup is nudged. Now measured against its live pose.
4. Tensor API index/data device split (above).
5. Quaternion order XYZW vs WXYZ (above).
6. **No dome light in the scene** — renders too murky to diagnose from.

**A measurement trap specific to pouring:** `in_target` counts particles inside the target's cavity CYLINDER. While the source cup hovers over the target during HOLD, its still-full contents sit inside that volume and are counted as "in target" — a false positive that vanishes when the arm retreats. Always read the POST-RETREAT value, never the peak. (`spilled=0` alongside a high in_target is the tell: liquid that truly poured and missed would land on the table.)

**Open before M3:** `create_simulation_view("torch")` returned **CPU** tensors — works but check the GPU path for throughput. Multi-env cloning still unverified.

### M2 gate result and a REGRESSION worth remembering (2026-07-21 session 4)

**M2 GATE FAILS: 1/8 cups clear the 60% bar (12.5%)**, config tilt 150 deg / rate 40 dps / hold 3 s / cup_scale 0.65:

| cup | scaled H | handle | transfer | pass |
|---|---|---|---|---|
| cup_0000 | 7.9 cm | no | 72% | YES |
| cup_0001 | 8.7 cm | no | 0% | no |
| cup_0002 | 8.9 cm | no | 0% | no |
| cup_0005 | 7.6 cm | yes | 0% | no |
| cup_0007 | 5.4 cm | no | 50% | no |
| cup_0010 | 4.4 cm | yes | 0% | no |
| cup_0012 | 7.0 cm | no | 48% | no |
| cup_0017 | 5.5 cm | no | 29% | no |

Two failure families, **both already documented in this repo before I wrote the pour grasp**:
1. **Handled cups: 0%.** A2 righting measured "handled 41% vs handleless 80% — the handle snags the perpendicular grasp", and "handle-aware grasp site" sits on the improvements backlog. Not applied here.
2. **Tall cups: 0%.** Diagnosed on cup_0002 by pose logging: the gripper LOSES the cup — gap 0.053 (holding) -> **0.000** (closed on nothing) at HOLD, cup left on the table at 80 deg tilt. `GRIPPER_CLOSED_M = 0.0` commands the fingers fully shut, and against a tapered cup grasped high (grasp_axis_frac 0.70) the cup wedges out.

**The regression:** the obvious fix — close onto the cup's own width instead of to zero — **broke the one working cup (72% -> 0%)**. The radius estimate interpolates base->top linearly and ignores `bulge_frac`, so on a convex cup it under-estimates: cup_0000's measured hold gap is **0.054 m** vs **0.048 m** estimated, i.e. the "fix" commanded a ~6 mm over-squeeze and crushed the cup out of the grip — the exact failure it targeted. Reverted; `_grip_closed_m` is kept in `run_pour.py` but **disabled with a warning**. Before re-enabling, model the bulge or probe the actual contact gap at CLOSE rather than predicting it from params.

**Lesson:** the cup registry's params describe an *authored profile*, not the collision width at an arbitrary height. Anything that needs a real width should MEASURE it (gripper gap at contact) instead of deriving it.

### M1 clip: cups interpenetrate — kinematic-kinematic pairs do not collide (user-spotted, 2026-07-21)

In `fluid_sandbox.py` both containers are created by `make_cup_container`, which applies `RigidBodyAPI` + `kinematicEnabled=True` (the pour is a scripted animation). **PhysX generates no contacts between two KINEMATIC bodies**, so the tilted source cup passes straight through the target cup in `media/m1-pour-clip.mp4`.

- **Does not invalidate M1's result:** particle-vs-kinematic collision does work, and whether the fluid pours/pools was the question M1 asked.
- **Does invalidate the clip as a demo artifact** — do not put it in the viewer or the writeup as-is.
- **Not present in M2:** `pour_scene.py` builds both cups as DYNAMIC rigid bodies (the robot must actually grasp one), so cup-cup collision is real.
- **If an M1-style clip is wanted for the writeup:** make the target cup dynamic (or a static collider) rather than kinematic, and re-render.

**Process note:** I reviewed these frames and called the pour "believable" without noticing the interpenetration — checking the fluid and the numbers while not checking the rigid bodies. Same class of miss as the rest of the session: verifying the thing under test and not the surrounding scene.

## 2026-07-22 (session 5) — task split, TASK 2 GATE PASSED, dataset generation

### Task 2 (lift) gate: 7/8 = 87.5% (bar >=60%) — PASSED

Two fixes, both of which had failed in earlier forms:

1. **Force-limit the gripper, do not position-limit it.** `GRIPPER_CLOSED = 0.0` at the stock 200 N finger force wedges tapered cups out of the grip (cup_0002: gap -> 0.000 mid-pour, cup toppled). The "obvious" fix — command a target just inside the cup's width — produces only stiffness x error ~= 4 N, and the cup simply stayed on the table while the arm lifted away (lift_dz 0.000). **The working answer is full close with `set_dof_max_forces` capped at 40 N.**
2. **Handle-aware grasp yaw.** `meshgen.py` always places the handle at the cup's LOCAL +x, so its world direction is just the cup's yaw. Closing the fingers on the handle-free +-y axis took handled cup_0005 from 0% to lift-success.

Only failure: **cup_0010** (4.4 cm scaled, the smallest) — too short to grasp at `grasp_axis_frac 0.70`; the fingers close on air (gap 0.000, held False).

### Task 3 (pour) still 1/8 — ruled out tonight

Improved qualitatively (cup_0007/0012/0017 now transfer 34-44% instead of 0) but the effective tilt still saturates ~105-112 deg against the 110 deg cliff. **Tested and rejected as fixes:** slower tilt rate (25 dps), longer hold (6 s), higher tilt command (170 deg), higher fill (0.70 and 0.85). The failures are cup-geometry-dependent and we do not yet have the mechanism.

### Per-stage labels must be sampled AT THE STAGE TRANSITION

`lift_success` scored at episode end always reads FALSE: RETREAT reopens the gripper (gap 0.080) and REPLACE puts the cup back (dz 0.000), so end-of-episode readings describe the tidy-up, not the lift. `run_pour.py` now snapshots cup height + grip gap when the controller leaves LIFT. This cost a full 8-cup gate run to discover.

### **Rendering cadence perturbs the physics outcome** (data-quality caveat)

Same seed, same cup (cup_0000, seed 7), only `simulation_app.update()` frequency differs:

| updates per episode | transfer |
|---|---|
| ~0 (capture_every 5000) | 69.4% |
| 325 (capture_every 4) | **0.0%** |
| 650 (record_every 2) | 67.2% |

So episode outcomes are **not** independent of how often we render. **Not fatal for the dataset** — each episode's label is computed in the same run that produced its frames, so labels and video always agree. But it does mean:
- **gate numbers measured without rendering do NOT transfer to recorded episodes**; quote them separately
- any comparison across datasets must hold the render cadence fixed, exactly like the solver settings
- a demo clip re-rendered at a different cadence may NOT reproduce a recorded episode's outcome — which is why the showcase clip should be built from the RECORDED FRAMES of a successful episode, not from a re-run

### Throughput

Recording costs ~2x sim time (172 s vs 83 s/episode: two 256^2 cameras every other control step). Measured **17 eps/hr with 4 workers + a demo render contending** — the A10 is GPU-bound, so adding workers helps far less than reducing rendered frames. 200 episodes would have been ~12 h; restarted at 150 episodes / 5 workers / 1150 steps.

### Two generation bugs and a gate-vs-pool gap (2026-07-22)

**BUG (cost ~2 h of the night): per-episode processes overwrote each other's data.**
`run_pour_batch.py` gave each WORKER a record dir, but every episode is its own
process, so each `EpisodeRecorder` restarted numbering at `episode_000000.npz`
and overwrote the previous episode — and truncated `episodes.jsonl`, which it
opens in `"w"` mode. Ten episodes reported `POUR_RECORDED`; four files existed.
**The pipeline logged success the whole time**, including healthy per-episode
stats, which is why it survived a spot check. Fix: one record dir per EPISODE
(`w{n}/ep{i:05d}`), merged afterwards with renumbering
(`hearth/scripts/merge_intermediates.py`).

**The 8-cup gate overestimated whole-registry performance.**

| stage | 8-cup gate (hand-picked) | 40-cup random pool (dataset) |
|---|---|---|
| lift | 87.5% | **61%** |
| pour | 12.5% | **3%** |

The gate cups were chosen earlier for diagnosis, not sampled from the pool the
dataset draws on — which includes cups like cup_0010 that cannot be grasped at
all at `grasp_axis_frac 0.70`. **Quote pool-sampled numbers on the card; a gate
should sample the population it claims to describe.**

**Throughput reality for M3 sizing.** The A10 runs at 97% GPU with rendering on,
and multi-process does NOT scale: 4 workers = 17 eps/hr, 5 workers = 11 eps/hr.
The lever is rendered-frame count, not process count. At 256^2 x 2 cameras,
~1k episodes is on the order of 14 GPU-hours, not the ~3 h a naive
multi-process estimate suggests.

## 2026-07-22 (session 6) — SIDE GRASP CRACKS THE POUR + realism port

### The pour task works now: 4/6 cups, up from 1/8

**User's insight, and it was right:** the tilt was being done by the wrong joint.
With a TOP-DOWN grasp, tilting the cup rotates about a horizontal axis =
`panda_joint6` (pitch), range ~[-0.02, 3.75] rad, and our start pose leaves only
~41 deg of headroom — which is exactly why effective tilt pinned at 105-112 deg
against the ~110 deg cliff no matter what we commanded. **Approaching from the
SIDE, perpendicular to the pour direction, makes the tilt a ROLL about the
gripper's own approach axis = `panda_joint7`, ~+-166 deg and symmetric.**

| cup | top-down | side grasp |
|---|---|---|
| cup_0000 | 69% | **96.9%** |
| cup_0001 | 0% | **88.7%** |
| cup_0002 | 0% | **88.9%** |
| cup_0007 | 50% | **71.7%** |
| cup_0005 (handled) | 0% | 0% |
| cup_0010 (handled) | 0% | 21% |

**LIFT 6/6, POUR 4/6.** Both pour failures are HANDLED cups — they need the
reorient task (turn the handle away) that does not exist yet. Handleless cups
pour reliably, so the reel/dataset restricts to them and says so.

**Parameters that mattered** (swept, not guessed):
* `side_pitch_deg = 40` — the lift task's value. At 15 deg the hand fouls the
  table, never reaches the grasp point, and closes on air.
* `side_grasp_frac = 0.50` (mid-body) — 97.4% vs 21.1% at 0.62. Mid-body
  straddles the widest part so the fingers seat (gap 0.057); higher up they
  pinch the wall (gap 0.013) and the cup slips out.
* `pre_grasp_standoff = 0.08`, `timeout_s = 6.0`.
* **Front-hemisphere approach is mandatory.** `psi +- 90 deg` gives two
  candidates and one of them points back INTO the robot base — unreachable. The
  selector now scores front-hemisphere alignment (cos of azimuth) ABOVE handle
  avoidance, matching the lift task's `side_azimuth_range` of +-1.2 rad about +x.

**A bug worth remembering: CLI defaults silently overrode the dataclass.**
`run_pour.py` passes `--side_frac`/`--standoff` explicitly into `PourCfg`, so
editing the dataclass defaults did NOTHING while the argparse defaults still said
0.62/0.10. An 8-cup gate ran the bad config and looked like a regression of the
realism port — I nearly blamed the distractor props. Isolating realism on/off
(identical results) is what cleared it. **If a config is exposed on the CLI, the
CLI default IS the default.**

### Realism port — it was never the architecture

The white-on-white scene had nothing to do with dropping ManagerBased. I simply
never dressed the pour scene: the lift/righting look comes from event terms, but
those are ordinary USD calls underneath (dome texture, material bind, prop
reference) and need no manager. `add_realism()` in `pour_scene.py` now wires
kitchen HDRI + PBR floor/table + coloured cups + distractor props straight from
the NFS assets, and prints a `[hearth] realism wiring: {...}` summary so a
missing asset fails loudly.

Asset-selection rules copied from the lift task (they encode its visual QA):
wood sets for the floor; `Tiles*`/`WoodFloor*` excluded from tables; and
**`Fabric*` sets are TABLECLOTHS, not bare tabletops** — picking one as the table
is why the tabletop still rendered pale white on the first attempt. Tablecloth is
now a 0.3-probability randomization axis, matching the lift dataset.

### Instance restore delta — the image driver version VARIES

This image shipped kernel driver **570.148.08**, not the 580 our restore
hardcodes, so the 580 userspace libs gave
`NVML_ERROR_LIB_RM_VERSION_MISMATCH` and **no GPU device at all** (Vulkan fell
back to llvmpipe). Fix: read the major version from `/proc/driver/nvidia/version`
and install the MATCHING `nvidia-utils/libnvidia-*-{VER}-server`, then
`nvidia-driver-{VER}-server` + reboot so kernel and userspace agree.
**The restore must detect the driver version, not hardcode it.**

### ROOT CAUSE FOUND: Kit was stepping physics behind our backs (2026-07-22)

**One setting fixes it:** `carb.settings.get_settings().set("/app/player/playSimulations", False)`.

We drive PhysX manually (`simulate()` + `fetch_results()`), but `simulation_app.update()` — which we must call to drive the render pipeline — **also advances simulations** in Kit's update loop. So every rendered frame injected an EXTRA, uncontrolled physics step on top of ours. More rendering = more spurious steps = a different trajectory.

Verified on cup_0000, fill 0.45, seed 5:

| capture_every | before | after |
|---|---|---|
| 100000 (~0 rendered frames) | 96.9% | **96.9%** |
| 6 (192 rendered frames) | ~52% | **96.9%** |

Bit-identical across render cadences after the fix.

**This RETRACTS the "rendering cadence perturbs outcomes" caveat** written on `DATASET-POUR-CUP.md` and in the session-5 notes. It was never a PBD/solver property — it was a double-stepping bug in our own loop. Consequences:
* The reel's ~22% success rate was an artifact; the same controller measures 4/6 unrendered and now renders at the same rate.
* **The shipped `hearth-pour-cup-v0` episodes were recorded WITH this bug** (the recorder calls `simulation_app.update()` every `record_every` steps), so their outcomes are affected and their labels reflect a corrupted trajectory. The dataset needs regenerating; the card must say so.
* It probably also explains part of the 70.8% audit rejection: extra physics steps between recorded frames make the action/observation stream look inconsistent, which is exactly what `alignment_gripper` flags.

**General lesson:** when you take over stepping from a framework, verify the framework has actually STOPPED stepping. "It renders" and "it does not simulate" are separate guarantees.

### OPEN: particle accounting does not balance — spill labels are not trustworthy (2026-07-22, user-spotted)

User noticed droplets on the table in the reel while `spill_frac` read **0.0% on every episode**. Checking the reel manifest, `transfer + spill` does not sum to 1:

| clip | transfer | spill | UNACCOUNTED |
|---|---|---|---|
| clip_000 | 90.9% | 0.0% | **9.1%** |
| clip_002 | 90.0% | 0.0% | **10.0%** |
| clip_003 | 94.1% | 0.0% | **5.9%** |
| clip_005/006/007 | ~99% | 0.0% | ~0.6% |

**Cause:** `spilled()` used a hard cut (z below ~3.6 mm above the table). Particles resting slightly higher — on a tablecloth, on the cup's outer wall, piled on other particles, on a distractor prop — counted as neither transferred nor spilled and vanished from the accounting.

**Consequence:** `transfer_frac` is fine, but **`spill_frac` is not**, and `pour_success` requires `spill <= 15%` — a clause that has therefore never bitten. **The "poured but made a mess" failure mode has been undetectable in every episode we have generated**, including the shipped dataset.

**Fix implemented (UNVALIDATED — needs an instance run):** `classify_particles()` in `fluid.py` puts every particle in exactly one of `in_source` / `in_target` / `on_table` / `elsewhere` and ASSERTS the four sum to N; table contact is proximity-based within the table footprint rather than a hard z cut. Wired into `PourScene.particle_report()` and logged by `run_pour.py` as `PARTICLE_BALANCE`, with the fractions added to `STAGE_RESULT`.

**To check on the next instance session:** run one episode and read `PARTICLE_BALANCE`. If `on_table` is materially non-zero, the old spill labels were wrong and every dataset generated so far needs its spill/outcome labels recomputed (they are derivable from recorded particle counts only if we start recording the full balance per step — currently `extras` records `in_target` and the OLD `spilled` only).

**Also noted by the user:** the procedural registry cups look visibly synthetic next to the distractor props, because the props are NVIDIA's authored, textured `sm_mug_*` assets while our cups are flat-coloured solids of revolution with no surface detail. Worth a texture/material pass on the registry before any showcase work.

## 2026-07-22 (session 7) — scene realism pass + TWO silent scene bugs found

Goal was the user's items 1/4/5 (cup material, scene randomness, fluid colour)
plus the blocking mass-balance validation. Items 1/4/5 landed, but most of the
session went on two bugs that only a RENDER could have caught — the numbers were
perfect throughout both.

### MASS BALANCE VALIDATED — and the old spill metric is confirmed broken

`classify_particles()` ran for the first time. The four buckets sum to N (the
assert holds). On cup_0000 / fill 0.45 / seed 5:

| | in_source | in_target | on_table | elsewhere |
|---|---|---|---|---|
| successful pour | 0 | 603 (97.1%) | **18 (2.9%)** | 0 |

**The old `spilled()` metric reads 0.0% on the same episode.** So the "poured but
made a mess" failure mode really was undetectable, exactly as suspected.

**But the headline number is NOT pour spill.** Those same 18 particles appear in
runs where the grasp FAILED and the cup never moved. It is settling loss: a few
particles are ejected over the rim as the fluid relaxes, before the robot touches
anything. Consequences:

* A `spill <= 2%` success bar applied to the RAW level would fail 100% of
  episodes on an artifact, not on behaviour.
* So spill is now measured as a **DELTA**: `run_pour.py` samples the balance at
  `--spill_baseline_step` (default 150 — fluid settled, cup untouched) and
  reports `spill_delta`/`spill_delta_frac`, with `spill_baseline_frac` recorded
  so a regression in the fill geometry stays visible instead of being absorbed.
* `wall_hugging` was added to the report to test the competing explanation —
  that the leftovers were liquid against the cup wall misclassified by the
  conservative cavity radius. It reads 0, so these are genuinely loose particles.

**Item 3 (tighten spill to <=2%) is still NOT applied.** The measurement is now
trustworthy, but the thresholds should be set against delta values from a real
multi-cup batch, not from one cup. That is the next step.

### BUG 1 — distractor props fouled the arm (silent, physics-level)

Raising distractors from 2 to 2-4 turned cup_0000/seed 5 from **97.1% transfer,
0 timeouts** into a **total grasp failure** (gripper closing on air, 3 timeouts).
Bisected: `--n_distractors 0 0` passed, legacy-table-with-props failed, so it was
the props and not the new table geometry.

Repositioning them out of the measured TCP envelope (x in [0.29, 0.46],
|y| <= 0.17) did NOT fix it — the arm's LINKS sweep far wider than its TCP.
**Fix: distractors are now visual-only** (`_make_decorative` disables the rigid
body and the colliders). Nothing in this task needs them dynamic; they are
camera clutter. Scene dressing can no longer change an outcome.

### BUG 2 — per-prop scale/yaw destroyed the ENTIRE render

Adding `SetScale`/`SetRotate` to the distractors produced a flat teal void: no
table, no floor, no cups. **The physics was perfect throughout — 98% transfer on
a pour whose video showed nothing.** That is the whole lesson of this session:
a green STAGE_RESULT says nothing about the image.

Root cause: the referenced prop asset carries its **own `xformOpOrder`**
(`[translate, rotateXYZ, scale]`), which composition brings onto our Xform. The
ops already exist, so `AddTranslateOp` raises outright and layering
XformCommonAPI scale/rotate on top silently corrupts the transform. Props are
back to **translate only**. Note prop scale is the same axis week 2 parked after
the 100x MultiUsd-scale incident — twice now that scaling these props has broken
something.

Found by bisecting `add_realism` with a new `HEARTH_SKIP=floor,table,cups,props,hdri`
env switch, which is kept for the next time.

**Retraction:** mid-session I concluded from `ComputeWorldBound` that
`/World/Table` was a 2x2x2 m cube at the origin (it reports the untransformed
extent for `Cube` prims). That was wrong — `HEARTH_SKIP=table,cups,props`
rendered a correctly sized counter. `ComputeWorldBound` is not trustworthy for
Cube prims here; the render is. `_set_trs` (explicit xform ops) was added while
chasing this and is harmless, but it fixed nothing.

### Items delivered

* **5 — fluid colour**: `FLUID_COLORS` (8 named drinks, not uniform RGB — a
  uniform draw reads as paint), sampled per episode, recorded as `fluid_color`.
  Cup colours are pushed away from the liquid colour so a brown cup of coffee
  does not read as empty.
* **1 — ceramic cups**: OmniPBR with `specular_level` and roughness sampled
  0.10-0.35 instead of a flat matte 0.35. Verified by eye: the cups now carry a
  specular highlight and read as glazed. They still have simpler geometry than
  the authored NVIDIA mugs beside them, but the material gap is closed. Option
  (b) — mixing the NVIDIA mugs in as real cups — was NOT done; they lack the
  `params.json` (height/radii/wall) the cavity and grasp geometry need.
* **4 — scene randomness**: full-height counter block + robot pedestal (the old
  5 cm slab and the robot base visibly floated above the realism floor — the
  same defect user QA caught on the lift task on 2026-07-15); per-episode key
  light ported from `lift_cup/events.randomize_key_light` (intensity 5k-80k,
  3000-7500 K, position jitter); showcase-camera eye AND aim jitter; 2-4 props.
* **Floor axis was dead**: keyed off `WoodFloor*`, which matches exactly ONE set,
  so every episode had identical boards. Widened to any `Wood0*`/`Tiles*`.
* **HDRI pool narrowed to domestic tags** via the manifest (11 of 40) — the
  "domestic-not-studio" fetch filter had also pulled surgery, gym_entrance,
  music_hall and an outdoor saloon. The dome is the light as well as the
  backdrop. `HEARTH_HDRI` now overrides the filter instead of being swallowed by it.
* **Target cavity fix**: `in_target()` and the mass balance counted arrivals
  against the SOURCE cup's cavity. The reel deliberately pairs a source with a
  wider target, so this under-counted transfer. Same-cup runs are unaffected,
  so no previously reported single-cup number moves.

### Known-imperfect, deliberately left

* The key SphereLight renders as a visible white ball. Authoring
  `visibleInPrimaryRay` (what Isaac Lab's light spawner writes) is a NO-OP here
  — tried and the ball stayed. Needs the light kept out of frame instead.
* `scene_contact_sheet.py`: short runs (30-150 steps) render before materials
  finish loading, so QA frames must come from real episodes. Its ffmpeg `tile`
  filter was also wrong (tiles frames of ONE input, not many inputs) — now PIL.

### Reel v2 + item 3 finally unblocked (end of session 7)

**`media/pour-v2/pour-reel-v2.mp4` — 8 clips, 64 s, 512^2.** Drawn from a
**RANDOM handleless pool, not cherry-picked cups**: 8 kept of 16 = **50%**,
against the ~25-35% the handoff predicted. 8 distinct source cups. This reel
needs no "these are cups the controller handles" caveat — the previous one did.

Per-clip (spill is now the DELTA over each episode's own baseline):

| clip | cup | fill | transfer | spill | baseline | fluid |
|---|---|---|---|---|---|---|
| 000 | cup_0009 | 0.59 | 92.8% | 7.00% | 0.24% | water_tint |
| 003 | cup_0062 | 0.74 | 87.7% | 11.54% | 0.64% | orange_juice |
| 005 | cup_0040 | 0.57 | 89.2% | 0.00% | 3.60% | coffee |
| 006 | cup_0000 | 0.54 | 97.0% | 0.00% | 3.03% | orange_juice |
| 009 | cup_0012 | 0.67 | 91.1% | 8.60% | 0.00% | coffee |
| 011 | cup_0036 | 0.63 | 98.1% | 0.79% | 0.63% | cranberry |
| 012 | cup_0042 | 0.50 | 97.5% | 0.00% | 2.47% | cranberry |
| 014 | cup_0031 | 0.64 | 93.8% | 6.25% | 0.00% | espresso |

**The baseline is per-episode, 0.00-3.60%** — it is cup geometry, not a constant,
which is why subtracting a fixed number would have been wrong too.

**THE SPILL CLAUSE FIRED FOR THE FIRST TIME.** Two episodes cleared the 60%
transfer bar and still failed: ep007 (cup_0077, 75%) and ep013 (cup_0004, 78%).
`pour_succeeded` has only two clauses, so both failed on spill > 15%. Under the
old metric — which read 0.0% on everything — **both would have been labelled
successful pours**. That is 2 of 16 episodes (12.5%) mislabelled in exactly the
way the mass-balance work predicted.

**Item 3 APPLIED, set from this data rather than guessed:**
* `PourSuccessCfg.max_spill` and `StageSuccessCfg.max_spill`: 0.15 -> **0.02**
* `PourOutcomeCfg.clean_spill_frac = 0.02` (new), `spill_frac` stays 0.15
* New outcome **`spilled_minor`** for the 2-15% band, + 2 fixtures
  (`tests/test_pour_outcome.py` now **12/12**)

Effect on the reel above: 4 of the 8 clips carry 6-12% spill, so under the new
bands they are `spilled_minor`, not clean pours. **The measured pour rate will
drop, and it should** — the mess was real and previously invisible.

**Also worth chasing: cup_0012 poured 91% at fill 0.666.** The session-6 note
"cup_0012 fails at every fill" is now wrong, or was fill-limited all along. The
"cups that never pour" investigation should be re-run against the current code.

### Instance + spend

A10 `138.2.237.143`, ~13:55-16:10 UTC = **~2.25 h ≈ $2.90** at $1.29/h.
Pre-terminate checklist run (tmux killed, caches re-rsynced to
`instance-state/`, logs archived to `logs-20260722c/`, reel copied to
`/lambda/nfs/hearth/media/pour-v2/`), then **TERMINATED via the Lambda API**
(verified `terminating`).

## 2026-07-23 (session 8) — Phase 1 (kitchens + joint6) DONE; Phase 3 randomization + IK-saturation finding

Executing `plan-b-complete-and-dataset.md`. Instance A10 `159.54.163.156` (us-west-1).

### Instance restore — the 570.148→570.195 mismatch recurred (documented path worked)
Kernel module shipped **570.148.08** and `nvidia-smi` worked out of the box, but
`apt-get install libnvidia-gl-570-server` pulled the **570.195** userspace
(`libnvidia-glcore.so.570.195.03`) → `NVML Driver/library version mismatch`,
Vulkan fell back to **llvmpipe** (no GPU render). Fix per `environment.md`:
`apt-get install nvidia-driver-570-server` (aligns the kernel module to 570.195)
+ reboot → `vulkaninfo` shows **NVIDIA A10** as device 0. This is now the third
image in a row to need the full-driver+reboot step; it is the norm, not the
exception.

### Phase 1a — HDRI kitchens + camera lift (DONE, validated by eye)
The pour scene was reading the whole 40-HDRI pool (loosely "domestic", 11 of
which only 3 were kitchens), so its backdrop was usually a lounge. The lift/right
datasets look like kitchens because they point at a CURATED subdir
**`assets/hdris-kitchen` (7 domestic interiors)** — which already existed on NFS.
`add_realism()` now defaults to that dir when present (HEARTH_HDRI_DIR overrides;
raw-pool + kitchen-tag filter is the fallback). Also lifted the showcase camera:
it aimed at z=0.10 (the tabletop) so it looked steeply down and the floor filled
the frame; now aims at z=0.32 (HEARTH_CAM_AIM_Z) with the eye lowered to 0.82, so
the pour sits lower-middle and the kitchen backdrop fills the upper frame.
Verified on a render — backdrop is now clearly a room, not a strip. (kiara is a
dim interior; the dome pool varies in brightness, consistent with lift/right at
intensity 1000.)

### Phase 1b — POUR_START_JOINT6 is LOAD-BEARING (not vestigial), comment was wrong
A/B on cup_0000 seed 5, known-good config (150/40/3.0), only joint6 start differs
(env-overridable via HEARTH_POUR_JOINT6):
| joint6 start | transfer | timeouts | outcome |
|---|---|---|---|
| **2.0 rad** (115°) | **97.1%** | 0 | lift+pour OK |
| 3.037 rad (174°, lift/right default) | **0%** | 3 | grasp fails |
The per-DOF trace explains it: the SIDE-grasp approach drives joint6 UPWARD;
from 3.037 the IK immediately **pins joint6 at its 215° limit during PRE_GRASP**
and can't reach the grasp point (closes on air). From 2.0 it rises to ~150° at
PRE_GRASP and then falls to ~38° through the tilt — never saturating. So the
override stays; the original comment blamed joint6 saturation during the TILT (a
top-down-grasp story the side grasp made obsolete) — it is the GRASP APPROACH
that saturates it. Comment corrected in `pour_scene.py`.

### Phase 3 — task-fidelity randomization implemented; exposes IK-saturation fragility
Added the axes that change the TASK (were all fixed): source/target spawn xy
(±0.03), source yaw (±0.5 rad), cup scale (0.55–0.72), cup mass (0.2–0.5 kg),
static/dynamic friction (0.7–1.3 / 0.5–1.1), and DATASET-camera jitter (front
±0.03m/±0.02 aim; wrist mount ±0.01m/±3°). All sampled from the seeded rng (so a
batch seed fully determines the episode), all recorded in params, `--no_task_rand`
freezes them for gates. Mass overrides the cup USD's MassAPI; friction binds a
per-cup PhysX material to the reference root; yaw rotates the cup (grasp reads it
live). No crashes; scene builds with the full draw.

**But randomization exposes controller fragility.** 8-seed gate on cup_0000
(task_rand ON): **lift 6/7, pour 1/7 strict.** Breakdown: 3/7 poured ≥60%
transfer (seeds 21/31/41 — two failed only on SPILL, a legitimate label), **3/7
are IK-saturation misses** (seeds 11/61/71: during TILT joint6 climbs into its
215° limit, effective tilt saturates ~85–90° below the ~110° pour cliff, liquid
dribbles onto the table → on_table 0.88–0.97), 1 lift fail. The saturation does
NOT correlate cleanly with any single axis (small AND large scales both saturate;
yaw≈0 seeds saturate too) — it is a grasp/tilt-geometry coupling that maps the
tilt onto joint6 instead of the joint7 roll the side grasp intends.

### Null-space posture term (NOTES item 6) — added, gated, but does NOT fix saturation
`DifferentialIKController` (dls) has no redundancy resolution. Added a null-space
posture bias toward the rest pose: `q += (I − J⁺J)·k·(q_rest − q)`,
`--posture_gain` (default 1.0). Ungated it BROKE the grasp (during the reach the
arm is far from rest by design; the bias fought it → seed 5: 3 timeouts, lift
fail). **Gated to TILT/HOLD only:** baseline seed 5 preserved (97→99%, 0
timeouts), but seeds 11/61/71 STILL saturate. Confirms the saturation is in the
RANGE space (the tilt EE orientation genuinely needs joint6 near its limit for
that geometry), which null-space biasing cannot touch — it only moves the
redundant DOF. Kept ON because it is outcome-neutral for transfer (null-space
only) and keeps recorded proprioception nominal, but it is NOT the saturation fix.
The real fix is a grasp-orientation / tilt-direction change that keeps the tilt a
joint7 roll across geometries — deferred (harder controls, uncertain).

### Phase 4 — dataset `hearth-pour-cup-v02` shipped (16 eps, audit-clean)
Generated with `--fixed_geometry` (pose/scale/yaw frozen at the tuned config,
safe axes randomized) + `--handleless_only`, 2 workers. Stopped at 16 episodes
(pipeline is ~6–8 eps/hr with recording; each episode is a fresh Kit process).
Post-processed: `merge_intermediates` → `convert_parallel` (lerobot env) →
`audit_dataset`.

- **16 episodes / 10,400 frames / 78 MB, 15 distinct source cups**, on NFS at
  `datasets/hearth-pour-cup-v02`.
- **Rates: lift 16/16 (100%), poured ≥60% 7/16 (44%), pour_success 3/16 (19%).**
  The poured-vs-clean gap is the strict 2% spill-delta bar (session 7) doing its
  job — most completed pours still spill >2%.
- **Stage-2 audit: 16/16 OK, 0 warn, 0 reject.** Observed max_joint_step
  0.087 rad, max_ee_step 0.039 m, max_frozen_frac 0.39 (down from v0's ~0.85 on
  the wrist cam — the realism scene + camera jitter helped), min_luma 32.
- **The v0 `alignment_gripper` 70.8% rejection did NOT recur: 0 episodes dropped
  at conversion.** This confirms it was the double-stepping physics bug (fixed
  session 6 with `playSimulations=False`) + the `record_every=3` subsampling, not
  a real misalignment. v02 uses `record_every=2` and the fixed loop.
- **Pipeline gotcha:** `audit_dataset.py` needs BOTH `pandas` (only in the
  `lerobot` env) AND `import hearth` (editable-installed only in the `hearth`
  env). Run it in the `lerobot` env with `PYTHONPATH=/lambda/nfs/hearth/repo` —
  it is otherwise lerobot-free (ffmpeg video decode, no LeRobot import).

### Session 8 forward items (for the next session)
1. **Robust tilt/redundancy control** is the real unlock — keep the tilt a
   `joint7` roll across cup geometries so Phase-3 geometry randomization (pose/
   scale/yaw) becomes viable. This is ahead of REORIENT: adding a new stage on a
   controller that only works at one geometry is premature.
2. REORIENT (handled cups) — still unbuilt; ~58% of the registry excluded.
3. Scale the dataset once (1) lands — v02 is verification-scale (16 eps).

### Instance + spend (session 8)
A10 `159.54.163.156` (us-west-1, the `hearth` NFS region), ~3.5 h at $1.29/h ≈
**$4.5**. Restore needed the full-driver+reboot step (570.148→570.195 mismatch).
Pre-terminate checklist run (tmux killed, temp intermediates + `.shards` deleted,
Kit caches re-rsynced to `instance-state/`, logs archived to `logs-20260723/`),
dataset left on NFS at `datasets/hearth-pour-cup-v02`, then **TERMINATED via the
Lambda API** (verified `terminating`).

## 2026-07-23 (session 9) — Phase 2 REORIENT BUILT; handled cups pour (0% -> ~50%)

User asked to complete all four phases. Relaunched an A10 (`146.235.222.221`,
us-west-1; same 570.148->570.195 driver+reboot restore). Phase 1 was already
done; built Phase 2 (REORIENT) and folded it into Phases 3/4.

### The reorient sub-machine
Added a stage-1 sub-machine to `pour_controller.py` (states `RO_PRE..RO_DONE`,
numbered from `RO_BASE=20` so the pour path's ordering comparisons are never
tripped). For a handled cup whose handle is not already clear, the robot grasps
it TOP-DOWN (a two-finger top-down grasp centres the TCP on the cup's vertical
axis), lifts ~6 cm, TWISTS the cup about its own axis (world-z wrist rotation),
sets it down, releases, retreats — then the normal pour runs. `compute()`
dispatches to `compute_reorient` vs `_compute_pour` by state. Wired into
`run_pour.py` (`set_reorient_target` + `reset_idx` before the loop) and
`stages.py` (`STAGE_OF_STATE`). `--no_reorient` / `--source_yaw` added for tests.

### Four bugs found and fixed, in order (each a silent failure)
1. **Wrong twist DESTINATION.** First version turned the handle "away from the
   target" (`psi+180`, i.e. -y). But the side grasp approaches from +x and its
   fingers close on the +-y axis, so -y is the WORST place — the finger clamps the
   handle (2/4 handled cups then failed to lift). **Fix:** target the handle to
   the far side of the grasp approach, `approach+180` (-x). Verified directly:
   spawning a handled cup with the handle already at -x pours 86-92% vs 0% at -y.
   -x is also ALONG the tilt axis, so the handle barely moves during the pour.
2. **The post-reorient POUR flung the cup off.** The pour's IK starts the tilt
   from whatever contorted posture the reorient ended in, and goes to a bad
   branch. **Fix:** return the arm to the clean pour rest pose between reorient and
   pour. First did it as a teleport (`reset_joints`); with the reset, cup_0008
   poured 87-90% via reorient (was 0%).
3. **Teleport would fail the dataset audit** (EE-step spike). **Fix:** a SMOOTH
   70-step joint-space home at the top of the loop, with the controller frozen at
   HOME (whose action echoes the current EE pose), so recorded frames stay
   alignment-clean. cup_0005 (handled) then pours 97.5% clean WITH recording.
4. **A narrow TARGET cup reads as 0% for ANY source.** An 8-cup gate with target
   `cup_0009` (narrow) scored 0/7 poured — INCLUDING known-good handleless cups
   (cup_0000 0.07). It looked like a catastrophic regression; it was the target.
   With target `cup_0000` (wide) the same cups pour 88-97%. **Fix:** the batch
   generator now restricts the target to cups whose top radius >= the source's.

### Result: handled cups pour
8-cup gate (4 handled + 4 handleless, `--fixed_geometry`, wide target): handled
cups **cup_0005 97%, cup_0008 88%** poured (cup_0003/0010 missed — the same
per-cup fragility handleless cups have). Handled cups now pour at ~the handleless
rate (~50%), up from **0%**. The reorient settling drift is real: a handled cup
settles ~37 deg off its spawned yaw, so twists run larger than nominal (~127-137
deg), within joint7's range. Success video:
`media/reorient/reorient-pour-cup0005.mp4`.

### Also this session
* `--fixed_geometry` now randomizes source YAW too (cosmetic for handleless,
  exercises the reorient for handled) — verified it does NOT regress handleless
  pours (cup_0000 same-cup still 98%).
* The batch generator gives handled sources 2000 steps (reorient + pour),
  handleless 1400.

### Phase 4 — dataset `hearth-pour-cup-v03` shipped (24 eps, handled + handleless, audit-clean)
`run_pour_batch.py --episodes 24 --workers 2 --n_cups 40 --fixed_geometry` (all
cups), then merge → convert (lerobot env) → audit.

- **24 episodes (12 handled + 12 handleless) / 20,400 frames / 135 MB**, NFS at
  `datasets/hearth-pour-cup-v03`.
- **lift 24/24, poured ≥60% 11/24 (46%): handleless 9/12 (75%), handled 2/12 (17%).**
- **Stage-2 audit: 24/24 OK, 0 warn, 0 reject.** `max_ee_step_m=0.041` — the
  smooth reorient→pour home is alignment-clean (a teleport would have spiked it to
  ~0.2 and failed C2). 0 dropped at conversion.
- **Handled-cup pool rate is low (17%)**, two causes documented on the card:
  random handle positions sometimes need a ~180° twist joint7 can't finish
  (handle lands short of -x, still fouls), and handle mass makes some tilts
  harder. Next: target the nearest clear-zone edge (twist ≤135°) + robust tilt.
- **Convert is NFS-I/O-bound and slow** (~40 min for 24 eps: per-frame PNGs
  written to NFS then encoded). Not a bug; budget for it.

### All four phases complete (sessions 8-9)
1. HDRI kitchens + camera + joint6 (session 8). 2. REORIENT — handled cups pour,
gate + video (session 9). 3. Task-fidelity randomization (mass/friction/camera/
yaw + appearance/fill/fluid), pose/scale fixed by the pour fragility. 4. Dataset
v03 with handled cups, audit-clean, carded.

### Open controls item (the real lever)
Both the handled-cup pool rate (17%) AND the frozen cup pose/scale trace to the
same root: the pour's tilt is not robustly a joint7 roll — off the tuned geometry
(or with a handle-mass asymmetry) joint6 saturates and the tilt stalls. Robust
tilt/redundancy control is the single change that would lift the handleless rate,
lift the handled rate, and re-enable geometry randomization (Phase 3's frozen axes).

### Instance + spend (session 9)
A10 `146.235.222.221` (us-west-1), a long build+generate session ~5.5 h at
$1.29/h ≈ **$7**. Restore needed the full-driver+reboot (570.148→570.195). The
reorient build took most of it (four silent bugs); generation + the NFS-bound
convert took ~3 h. Pre-terminate checklist run (tmux killed, `.shards` + raw npz
deleted, success video copied to NFS `media/reorient/`, caches re-rsynced, logs
archived to `logs-20260723b/`), dataset + video left on NFS, then **TERMINATED
via the Lambda API** (verified `terminating`).
