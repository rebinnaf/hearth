---
title: Week 4 — requirements & steps
status: done
owner: hearth-team
updated: 2026-07-15
parent: initialization-plan.md
superseded_by: 
---

# Week 4 — Scale: Requirements & Step-by-Step Guide

> **Summary.** Week-4: scale — headless vectorized generation, 5–10k episodes with labeled failures, and cost/throughput figures. Delivered v0.4 (the 5k set).

**Objective:** one command generates a **5–10k-episode** LeRobot dataset with
**20–30% deliberate failures**, unattended, with measured throughput and a
generation-cost figure for the writeup. This week the pipeline becomes the
product's economics.

**Starting point (tag `v0.3-week3`):** two-stage pipeline proven at 100
episodes; alignment verified; ~TBD eps/hr recording at 8 envs on A10;
conversion ~TBD; intermediates 157 MB/ep.

> Drafted 2026-07-14 (night before Day 4/5 wrap of week 3). Numbers marked TBD
> get filled from the week-3 100-ep run.

---

## 1. Requirements & design decisions

### 1.1 Deliberate failures (20–30% of episodes) — labs want failure data
Failure injection lives in the **controller**, sampled per episode, and every
injected parameter is **recorded in PARAMS** (failure analysis by condition is
a product feature, same as randomization):

| Mode | Mechanism | Expected outcome |
|---|---|---|
| `offset_grasp` | lateral offset 2–5 cm on grasp target | miss / rim glance / knock-over |
| `early_release` | open gripper 0.3–1.5 s into LIFT/HOLD | drop from height |
| `shallow_descend` | descend stops 2–4 cm high | fingertip pinch → slip |
| (natural) | no injection, task just fails | ~5% baseline |

- Sampling: per episode draw `failure_mode` (none w.p. ~0.75); params logged as
  columns (`failure_mode`, `failure_offset_m`, …). Success label stays honest —
  injected episodes that accidentally succeed keep `success=true`.
- Keep the taxonomy small and visually distinct; pixel-QA a sample of each mode
  (week-3 convention: rerun .rrd spot-checks).

### 1.2 Batched generate → convert → delete (storage math forces it)
10k episodes × 157 MB intermediates ≈ **1.5 TB** — exceeds nothing on the
1.4 TB local disk *only if* batched. Design: generation loop emits batches of
N episodes (N≈250 ≈ 40 GB), converter consumes batch k while batch k+1
records, intermediates deleted after each converted batch verifies (loader
pass + episode count). Final dataset (~TBD GB at ~0.9 MB/ep video) accretes in
ONE LeRobotDataset on local disk; moved to NFS at the end (NFS small-file IO
is 5×+ slower for the PNG-staging encode — week-3 lesson).

- Converter currently reprocesses a whole dir; needs `--start/--end` episode
  range args (or a consumed-manifest cursor) + resume-safe `LeRobotDataset`
  open (v3 API supports appending across process runs — verify on Day 1).
- Try `streaming_encoding=True` (lerobot 0.4.4) on a pilot batch: encodes
  video during add_frame, skips PNG staging entirely. If stable, the separate
  converter stage collapses to near-free.

### 1.3 Throughput & cost accounting (goes in the writeup)
- Track per run: eps/hr recording, eps/hr conversion, $/1k episodes, GB/1k
  episodes (intermediate + final), decode frames/s on the final set.
- Target: 10k episodes in ≤ 2 unattended overnight runs.
- **RunPod decision:** A6000 48 GB @ $0.49/hr vs Lambda A10 @ $0.75/hr — 35%
  cheaper, 2× VRAM (→ try 16 envs). Payment failed in week 1; retry card
  before committing. Migration cost: rerun environment.md restore (~15 min
  worked on Lambda; RunPod images differ — budget half a day, timebox it,
  fall back to Lambda if it fights back).

### 1.4 Robustness for unattended runs
- tmux + `timeout` + heartbeat logging (episodes.jsonl IS the heartbeat).
- Resume-safe generation: `--episodes` counts *completed* episodes; a crashed
  run resumes by reading the manifest count.
- Disk-space guard in the recorder (abort cleanly < 60 GB free).
- GPU OOM watch at 16 envs with 2 cameras (why 8 envs was week-2's ceiling).

## 2. Step-by-step days

### Day 1 — failure injection (~4–5 hrs, instance ON)
`FailureCfg` in grasp_controller (modes + ranges), sampling in reset path,
PARAMS plumbing, 20-ep pilot @ ~50% injection, **pixel-QA each mode via .rrd**.
Exit: every mode visually convincing, params recorded, natural+injected
failure rate ≈ target.

### Day 2 — batched pipeline (~4–5 hrs, instance ON)
Batch orchestrator script (record N → convert N → verify → delete), converter
range args, streaming_encoding pilot, resume test (kill mid-batch, resume).
Exit: 500-ep pilot end-to-end unattended, numbers logged.

### Day 3 — platform decision + dress rehearsal (~3 hrs)
RunPod retry (timeboxed); whichever box wins: 1k-episode rehearsal run,
extrapolate cost; fix whatever breaks. Exit: go/no-go for the big run + final
$/1k figure.

### Day 4 — the 10k run (mostly unattended)
Launch overnight; morning verification (full loader pass, success-rate split
by failure_mode, decode throughput); move to NFS; sample-grid image for the
writeup. Exit: **10k-episode dataset + cost figure.**

### Day 5 — buffer + WEEK4.md + tag `v0.4-week4`
Stats tables, known issues, week-5 entry points (the viewer reads
params.parquet — confirm column set is frozen).

### Post-QA additions (2026-07-15, from user review of the 5k set)

User verdict on failure episodes: content ✅, but 256² looks poor to human
eyes. Decision: training sets stay 256² (policy-standard, matches
ACT/diffusion-policy inputs); human-facing surfaces get a high-res showcase.

1. **Camera resolution is now a knob** (`CamCfg` / `HEARTH_CAM_RES` /
   `run_grasp.py --cam_res`) — done, also a scenario-as-code selling point
   for the week-5 card.
2. **Next instance session (can fold into the 10k top-up):**
   - benchmark 512² recording throughput first (expect 3–4× pixel cost;
     measure, don't guess — goes in the timings table);
   - generate the **512² showcase set: 100 episodes**, `fail_frac 0.3`
     (user decision 2026-07-15: keep it small — GPU cost; a demo needs only a
     handful of pretty episodes). One command:
     `run_grasp.py --record <dir> --cam_res 512 --episodes 100 --fail_frac 0.3 --num_envs 8 --headless --enable_cameras`
     then `convert_parallel.py`. Est: intermediates ~63 GB, dataset ~1 GB,
     well under $1 of GPU at measured rates;
   - 10k top-up at 256² with **fail_frac 0.3** and the tightened early-release
     window (≤1.0 s, applied in GraspCfg) → ~20–26% failure mix.
3. Storage note for 10k: 1.57 TB intermediates > free disk → the batched
   generate→convert→delete orchestration (§1.2) becomes mandatory there.

## 3. Pitfalls to expect
- Failure modes that look fake (arm teleports, physics pops) — tune ranges,
  QA pixels, not just labels.
- Conversion falling behind generation → batch queue grows unbounded; the
  orchestrator must block generation if >2 batches pending.
- One corrupt episode poisoning a 10k conversion — converter must skip+log,
  not die (record skipped indices in the dataset card).
- Appending to a LeRobotDataset across process restarts — verify episode
  indices stay contiguous; if the API fights it, convert per-batch datasets
  and concatenate at the end (lerobot has no official concat — prefer ONE
  dataset kept open per run).
- Cost surprise: log spend after every session in NOTES.md (week budget ≤ $40).

## 4. Week 4 exit criteria
- [ ] Failure injection: 3 modes, params recorded, pixel-QA'd
- [ ] Batched pipeline: unattended 500-ep pilot clean
- [ ] 5–10k dataset, loader-verified, failure mix 20–30%
- [ ] Throughput + $/1k + GB/1k in NOTES.md, decode number for the card
- [ ] WEEK4.md + tag `v0.4-week4`
