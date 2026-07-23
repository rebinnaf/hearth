---
title: Plan 1a — dataset quality & audits (Part A)
status: done
owner: hearth-team
updated: 2026-07-18
parent: dataset-generation-plan.md
superseded_by: 
---

# Plan 1 Part A — requirements and steps (dataset quality upgrades)

> **Summary.** Part A of dataset generation: per-episode audits, coverage surfacing, an observed-outcome taxonomy, and trajectory diversity — the quality layer under plan-1.

Working doc for Part A of `../../dataset-generation/plan.md`: per-episode audits, coverage surfacing, observed-outcome taxonomy, trajectory diversity. Companion to STATUS.md — update the checkboxes here as steps land.

**Agreed scope decisions (2026-07-18):**
- The 10k regeneration (Part A's formal exit criterion) is **deferred** until Plan 2 needs it. Part A is built and validated on the two local datasets (`datasets/hearth-lift-cup-demo-v2`, `datasets/hearth-lift-cup-100ep`) plus one small instance session.
- Mac-side tooling is lerobot-free (pandas/pyarrow/numpy in `~/.venvs/hearth-lerobot` + ffmpeg), same discipline as `build_viewer_data.py` / `rerun_local.py`.
- Steps 1–4 are Mac-only (zero GPU spend); steps 5–8 are sim-side code written on the Mac; step 9 is one batched instance session that validates everything.

---

## Architecture

**Two-stage audit, one shared vocabulary** (`hearth/data/audit_common.py`: thresholds dataclass, `ok|warn|reject` verdicts, flag→severity map, report schema):

- **Stage 1 — intermediates audit** (`audit_intermediates.py`, numpy-only): runs on recorder output (npz + `episodes.jsonl`) where privileged signals (cup pose) exist. Writes `<record_dir>/audit.jsonl` + `audit_summary.json`. The converter consumes these verdicts and skips rejects.
- **Stage 2 — shipped-dataset audit** (`audit_dataset.py`, Mac): runs on final LeRobot-v3 datasets, no lerobot import. Writes `<dataset>/audit_report.json` next to `params.parquet`. Independent re-verification of the shipped artifact; this is what the dataset card cites.

**Outcome taxonomy** — observed OUTCOME, orthogonal to the injected cause (`failure_mode` column is unchanged):

| outcome | detection (sim-side, per-step cup pose + state/action) |
|---|---|
| `success` | latch fired AND held at end (cup high, fingers in holding band, close commanded) |
| `success_then_drop` | latch fired but final cup_z back near table — the known ~2.8 % early-release caveat (WEEK4.md) |
| `drop_during_lift` | no latch; cup rose ≥ 5 cm then returned. Evidence: `released` (open was commanded) vs `slip` (cmd stayed closed) |
| `miss` | cup never rose > 2 cm and finger gap < 8 mm after CLOSE (pinched air) |
| `knock_over` | cup tilt > 60° from upright, or xy-displaced > 5 cm from settled pose, without lift |
| `stall_timeout` | controller state-machine timeout, no grasp |

Classified once in numpy (`hearth/data/outcome.py`) at recording time — an implementation *independent* of the torch `SuccessTracker`, so the audit can cross-check them (`label_mismatch`). `success` column semantics stay frozen (latch) for comparability with the 5k set; strictness is a conversion knob `--label_policy {keep,relabel,reject}` (default `keep`).

## Audit check catalog

Stage 2 (shipped dataset; per episode unless noted):

| id | check | severity on fail |
|---|---|---|
| C1 | tensor sanity: NaN/inf, state dim 16 / action dim 8, quat norms ≈ 1, gripper cmd ∈ {−1,+1} | reject (NaN/dim) / warn (norms) |
| C2 | teleport: max per-step joint / EE-pos deltas vs thresholds (50 fps) | reject |
| C3 | index integrity: `frame_index` contiguous, lengths match meta, global index ranges consistent, per-episode stats envelope matches actual data | reject / warn (stats) |
| C4 | video: ffprobe packet count per chunk vs summed lengths (dataset-level); per-episode raw decode → non-black, non-frozen (HOLD keeps scenes legitimately static — only near-total identity rejects) | reject |
| C5 | label heuristics (shipped-data proxy, no cup pose): success episodes must end gripper-closed with finger gap in holding band; open-after-close in a success episode flags `label_release_before_end` | warn |
| C6 | params sidecar: row per episode, `failure_mode` in enum, success rate; missing optional columns (100ep schema) = skipped, not failed | warn |

Stage 1 (intermediates) adds: recorded `stale_frame_frac` threshold, black frames on raw npz RGB, both alignment witnesses generalized from `check_alignment.py` (gripper causality + HOME echo), and — when cup-pose extras are present — full outcome classification + label cross-check.

## Steps and exit criteria

- [x] **0. This doc** + STATUS.md pointer.
- [x] **1. Shipped-dataset audit** (`audit_common.py`, `audit_dataset.py`) — done 2026-07-18. Both local sets pass clean (~2.3 min each, full video decode); `audit_report.json` written into both dataset roots. Planted-defect test: NaN, EE teleport, dropped frame, flipped success label, black video, frozen video — all caught (parquet defects on a scratchpad copy of demo-v2; video detectors on synthetic clips). One real fix during verification: "open at end" is judged against the episode's own initial gap (wide-cup holds sit ~3 mm below full open — a fixed threshold false-positived 5 legit episodes on 100ep).
- [x] **2. Viewer surfacing** — done 2026-07-18. `build_viewer_data.py` reads `audit_report.json` (per-episode verdict/flags + outcome into `episodes.json`, summary + hdri count into `index.json`; clips now skip-if-exists so reruns are cheap); stats page has a `?d=` dataset picker + outcome/failure-mode/HDRI CategoryBars + audit rejection-rate tile; landing table has an Audit column. `tsc` + `next build` clean; **visual QA pending user** (`npm run dev`).
- [x] **3. Outcome classifier** — done 2026-07-18. `hearth/data/outcome.py` (pure numpy, evidence dict incl. slip-vs-released drop cause); `tests/test_outcome.py` — 9 fixtures pass incl. success-then-drop and the wide-cup regression case.
- [x] **4. Intermediates audit** — done 2026-07-18. `hearth/data/audit_intermediates.py` (npz-level checks, generalized alignment witnesses, privileged outcome/label cross-check when cup-pose extras exist; writes `audit.jsonl` + `audit_summary.json`); shared array checks refactored into `audit_common.py`. Fixture test: 8 episodes, good one passes, all 7 planted defects caught with no cross-contamination.
- [x] **5. Conversion-time rejection** — code done 2026-07-18 (runtime validation in step 9). `convert_to_lerobot.py --audit {auto,require,off}` skips stage-1 rejects; `--label_policy {keep,relabel,reject}` for label_mismatch episodes (relabel uses the audit's classified outcome; outcome column injected into params when the recording predates step 6); ships `audit_report.json` with per-episode records under new indices + rejection accounting. `convert_parallel`/`aggregate_batches` merge shard/batch reports via `merge_conversion_reports` (Mac unit-tested); aggregate warns under `--min_hdris` (default 3).
- [x] **6. Privileged extras** — code done 2026-07-18 (instance smoke in step 9). Recorder `extras` (cup_pos/cup_quat/controller_state → npz + meta.json list, never shipped) + `buffers()`; run_grasp classifies outcome pre-flush → `outcome` + `outcome_evidence` in episode params. Mac-verified: recorder round-trip with extras + intermediates-audit I5 on its output.
- [x] **7. Strategy variants** — code done 2026-07-18 (**instance gate in step 9 — riskiest sim change**). `GraspCfg`: `side_grasp_frac` (horizontal approach at random azimuth, hand-z along approach, mid-body `side_grasp_z=0.03`), `speed_scale` cap on commanded-target lead during PRE_GRASP/DESCEND (off by default; HOME echo untouched — alignment witness preserved), `pause_prob/pause_s` extra dwell at a sampled arrival. `strategy_params()` recorded; run_grasp flags `--side_frac --speed_jitter --pause_prob` + per-strategy success breakdown.
- [x] **8. Scene diversity** — code done 2026-07-18 (pixels in step 9). 3 new Fabric PBR sets in fetch defaults (download-verified); `tablecloth_prob=0.4` fabric-vs-hard split inside `randomize_table_texture` (records `tablecloth`); `randomize_distractors` records `distractors.count/names`; viewer charts strategy + table surface. Backdrop floor enforced by step 5's aggregate check.
- [ ] **9. Instance session (~2–3 h).** (1) fetch fabric PBR → NFS; (2) 8-ep `--record` smoke with extras → `audit_intermediates` on real data; (3) 20-ep top-down regression gate; (4) 20-ep side-grasp gate + tune; (5) 60-ep mixed run (`fail_frac 0.3 --side_frac 0.3 --pause_prob 0.2`, tablecloth + distractors) → convert `--audit require`; (6) rsync → Mac audit + viewer rebuild → stats QA with user → STATUS/NOTES → user commits. **This is the Part A exit gate at small scale.**
- [x] **10. Camera realism: deferred** — done 2026-07-18 as specified: unwired `cam_noise_std` / `cam_exposure_ev` on `RandomizationCfg` + note on roadmap item D2c.

## Notes / gotchas

- Two params schemas coexist: 100ep predates failure injection (no `failure_mode`/`hdri`/`batch` columns). All audit/coverage code treats params columns as optional.
- `hdri` is per-RUN (single global dome prim) — backdrop coverage counts per batch, never per episode.
- Shipped parquet has no cup pose (privileged, intermediates-only) — full label re-verification lives in Stage 1; Stage 2's C5 is a deliberate proxy.
- Teleport thresholds: observed maxima on the shipped sets (2026-07-18, demo-v2): max joint step 0.052 rad, max EE step 0.036 m per step at 50 fps. Thresholds set with ~3× headroom: `max_joint_step_rad=0.2`, `max_ee_step_m=0.10` (a real teleport — cup respawn, reset leak — is ≥ 0.3 m).
- demo-v2 label-check result: 0 flags is **correct** — all 17 early_release episodes are labeled failure because the ≤1.0 s release-window fix (user QA 2026-07-15) landed before this set was generated. The ~2.8 % `success_then_drop` caveat lives in the 5k set (NFS) — audit it in step 9.
