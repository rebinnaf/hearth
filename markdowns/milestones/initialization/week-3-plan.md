---
title: Week 3 — requirements & steps
status: done
owner: hearth-team
updated: 2026-07-11
parent: initialization-plan.md
superseded_by: 
---

# Week 3 — Data Pipeline: Requirements & Step-by-Step Guide

> **Summary.** Week-3: the data pipeline — record episodes to LeRobot v3, round-trip through the loader/visualizer, and ship the 100-episode dataset. Delivered v0.3.

**Objective:** by end of week 3, one command records fully-labeled grasp episodes straight into **LeRobotDataset v3** format, and a 100-episode dataset round-trips through LeRobot's own loader and visualizer. This is the week the project starts producing *product* rather than infrastructure.

**Starting point (tag `v0.2-week2`):** 95% grasp success under full recordable randomization; per-episode PARAMS dict already assembled in `run_grasp.py`; 2 TiledCameras (RGB+depth, 256×256) proven headless/multi-env; ~1,300 eps/hr @ 8 envs measured without recording.

> ⚠️ Format note: LeRobot released **v3.0** (chunked parquet + per-camera chunked MP4s + unified `meta/episodes` parquet). All docs links in NOTES.md (2026-07-11 entry). Cardinal rule: **write through the `lerobot` library's dataset-creation API — never hand-roll the directory layout.** Codecs, chunking, fps bookkeeping, and loader compatibility come free.

---

## 1. Requirements & design decisions (settle on Day 1, not mid-week)

### 1.1 New dependency: `lerobot`
- Install into the `hearth` conda env on the instance. **Risk: dependency conflict** — lerobot pins its own torch; Isaac needs torch 2.7.0+cu128. Try `pip install lerobot` with `PIP_CONSTRAINT` holding torch; if pip tries to move torch, **fall back to the two-stage design** (below) with lerobot in its own venv. Record the outcome in environment.md either way.
- **One-stage vs two-stage:** one-stage = sim process writes LeRobotDataset directly (simplest, try first). Two-stage = sim dumps a cheap intermediate (npz/png per episode) and a separate converter process (lerobot venv) builds the dataset. Two-stage also decouples sim throughput from video-encoding cost — keep it in the back pocket for week 4 regardless.

### 1.2 Schema (freeze this, document in DATASET.md)
| Key | Content | Shape/type |
|---|---|---|
| `observation.images.cam_front` | RGB | 256×256×3, video |
| `observation.images.cam_side` | RGB | 256×256×3, video |
| `observation.state` | joint pos (7) + finger joints (2) + EE pos (3) + EE quat (4) | (16,) float32 |
| `action` | IK-Abs command: EE pos (3) + quat (4) + gripper (1) | (8,) float32 |
| per-episode | success (bool), PARAMS dict (randomization record), task string | metadata |

- **fps = 50** (control rate: physics 100 Hz, decimation 2). Verify the camera actually refreshes every control step (`render_interval = decimation`) — one stale-frame check on Day 2.
- **Depth**: MP4 is lossy/8-bit — wrong for depth. Decision point with measurements on Day 2: (a) float16 npz sidecar per episode (256² ≈ 50 MB/ep — too heavy at 10k), (b) downscale depth to 128², (c) ship RGB-only for the demo dataset and offer depth as a premium option. Default assumption: **(c) for the 100-ep set, record the decision**, keep the capture code path working.
- **Params → metadata:** verify on Day 1 whether v3 `meta/episodes` accepts custom columns; fallback = `params.parquet` sidecar keyed by `episode_index`. Either way the PARAMS dict ships with the dataset — it's the differentiator.
- **Failures are data:** do NOT filter failed episodes; record success as a label. (~5% natural failures expected; week 4 adds deliberate ones.)
- **Task string** (v3 wants one): `"pick up the cup and lift it"`.

### 1.3 Code layout
- New: `hearth/data/__init__.py`, `hearth/data/recorder.py` — an `EpisodeRecorder` that buffers per-step frames/state/actions, takes the PARAMS dict + success at episode end, and flushes via the lerobot API.
- `run_grasp.py` gains `--record <dataset_dir>` (mutually exclusive with `--video`); stays thin — all recording logic lives in the recorder.
- Never bypass `hearth/utils/success.py` for the label.

---

## 2. Step-by-step days

### Day 1 — lerobot install + API spike (~3–4 hrs, instance ON)

1. Restore instance (environment.md — includes the 4-lib one-liner).
2. Install lerobot per §1.1; document conflicts + resolution in environment.md.
3. **API spike, no sim:** tiny script creating a 2-episode dataset from synthetic arrays (random images + states) through the lerobot creation API. Prove: dataset creates, loads back, video decodes, episode metadata (incl. a custom column or sidecar) survives.
4. Success criterion: the spike dataset loads with `LeRobotDataset(...)` and returns correctly-shaped tensors.

### Day 2 — the recorder (~5–6 hrs, instance ON, the hard day)

1. Implement `EpisodeRecorder`; wire `--record` into `run_grasp.py`.
2. Alignment details to get right (write tests-by-print, they're cheap):
   - obs/action pairing: the recorded action at step *t* must be the one *emitted from* obs *t* (watch the one-step lag in the loop; the current loop steps first, computes after),
   - episode boundaries at auto-reset: the post-reset observation belongs to the *next* episode,
   - include the HOME/settle phase frames (policy should learn stillness too) — but document it.
3. Stale-frame check: camera tensor must change every control step.
4. Depth measurements + decision per §1.2.
5. Record a **10-episode dataset** to NFS; spot-check sizes, decode one video, read back params.
6. Success criterion: 10-ep dataset loads, images play, `observation.state`/`action` shapes right, success + params readable.

### Day 3 — round-trip + visual verification (~3–4 hrs, instance partly ON)

1. Load the dataset with LeRobot's loader into a `DataLoader`, iterate batches, check dtypes/ranges (images uint8 vs float — know what the loader returns).
2. Run LeRobot's dataset visualizer on the 10-ep set (can run on the Mac — sync the dataset over; no GPU needed) and *watch* episodes: arm moves, cup varies, no gizmos, no stale frames. Pixel-QA is a standing convention now.
3. Fix whatever the round-trip exposes (there will be something: fps metadata, channel order, video timestamps).
4. Success criterion: episodes visibly correct in LeRobot's own tooling, not just ours.

### Day 4 — the 100-episode dataset (~4 hrs, instance ON)

1. Fresh full run: `run_grasp.py --record ... --num_envs 8 --episodes 100 --headless --enable_cameras`.
2. Measure and log: episodes/hour **with recording on** (the delta vs 1,300/hr = the encode+IO tax), dataset size on disk, natural success rate.
3. Verify: full loader pass over all 100 episodes; quick decode-throughput number (frames/s reading back — the ABC-paper metric, goes on the dataset card).
4. Draft `../../initialization/dataset-lift-cup.md` (the dataset card): schema table, randomization axes + ranges, success stats, generation cost, decode throughput, sample grid image, PARAMS example.
5. Sync dataset to Mac (or push to HF Hub private repo — stretch).
6. Success criterion (week exit): **100 episodes, LeRobot-native, loader-verified, visualizer-verified, with per-episode randomization params.**

### Day 5 — buffer + report (~2–3 hrs, instance OFF unless fixing)

1. Fix Day-4 leftovers.
2. `week-3-report.md`: pipeline architecture (one/two-stage + why), schema, throughput/size/cost table, round-trip evidence, known issues, week-4 entry points (scaling knobs: num_envs, two-stage split, deliberate-failure injection).
3. Update ../notes.md; commit; tag `v0.3-week3`; terminate; spend log (budget this week: ≤ $10).

---

## 3. Pitfalls to expect

- **torch conflict on lerobot install** — the #1 risk; that's why it's Day 1 morning, with the two-stage fallback ready.
- **Video encoding is CPU work** — ffmpeg during recording will eat sim throughput in one-stage mode; the 30-vCPU box helps. Measure, don't guess; if the tax exceeds ~40%, switch to two-stage.
- **Obs/action off-by-one** — the classic imitation-learning data bug; invisible in playback, fatal for training. Check it explicitly with a printed trace of one episode.
- **Auto-reset frame leakage** — last frame of episode N+1's world appearing as episode N's final frame.
- **uint8 vs float, RGB vs BGR, HWC vs CHW** — decide at the recorder boundary, assert once per run.
- **NFS write throughput** — video chunks to NFS may be slow; if IO-bound, write locally (`/home/ubuntu`) and rsync to NFS at end of run.
- **Don't gold-plate the visualizer step** — LeRobot's own tooling passing is the bar; the custom web viewer is week 5.

## 4. Week 3 exit criteria (all must be true)

- [ ] `lerobot` writes our episodes natively (or documented two-stage equivalent)
- [ ] Schema frozen + documented (DATASET.md draft)
- [ ] Obs/action alignment explicitly verified on a traced episode
- [ ] 100-episode dataset: loader pass ✅ + visualizer spot-check ✅
- [ ] Per-episode randomization params readable from the shipped dataset
- [ ] Recording-on throughput + size + decode numbers in NOTES.md
- [ ] `week-3-report.md` + tag `v0.3-week3`
