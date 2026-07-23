---
title: Week 2 — requirements & steps
status: done
owner: hearth-team
updated: 2026-07-11
parent: initialization-plan.md
superseded_by: 
---

# Week 2 — Domain Randomization: Requirements & Step-by-Step Guide

> **Summary.** Week-2: domain randomization — cup pose/scale/mass/friction, table textures, lights, two cameras, and per-episode parameter recording. Delivered v0.2.

**Objective:** by end of week 2, a single config dataclass drives every axis of randomization (cup pose/scale/color, table texture, lighting, physics, cameras), one command generates visually diverse episodes at ≥50% grasp success, and a 3×3 grid image proves the diversity. Every sampled parameter is recordable per episode — that's a week-3 requirement being built now, and it's a product differentiator (customers filter datasets on these).

**Starting point (from week 1, tag `v0.1-week1`):** `Hearth-Lift-Cup-v0` stable, scripted grasp 20/20 on randomized spawns, cup-spawn randomization already flows through the event manager (`reset_object_position`). Restore recipe in `../../initialization/environment.md` (~5 min).

> ⚠️ Version note: everything below was verified against the pinned Isaac Lab v2.3.2 source in `vendor/IsaacLab` — the named event functions all exist in `isaaclab/envs/mdp/events.py`. Where docs and source conflict, source wins.

---

## 1. Requirements

### 1.1 Infrastructure (unchanged)
Same A10 instance flow as week 1. Budget target: ≤ $15 for the week (~2–4 hr sessions/day, terminate daily). New Lambda image needs the 4 NVIDIA userspace libs (environment.md one-liner).

### 1.2 New assets
- **8–12 CC0 tabletop textures** (wood, laminate, stone, cloth) — sources: ambientCG.com or polyhaven.com, 1–2K resolution JPG/PNG is plenty. Store on NFS at `/lambda/nfs/hearth/assets/textures/` and mirror a few into the repo under `assets/textures/` for reproducibility.
- No new Python dependencies.

### 1.3 Isaac Lab tools we build on (all shipped, verified in v2.3.2)
| Randomization axis | Tool | Mode |
|---|---|---|
| Cup spawn pose (already in) + yaw | `mdp.reset_root_state_uniform` | reset |
| Cup scale | `mdp.randomize_rigid_body_scale` | startup (⚠ see pitfalls) |
| Friction (cup + fingers) | `mdp.randomize_rigid_body_material` | startup |
| Cup mass | `mdp.randomize_rigid_body_mass` | startup |
| Cup color | `mdp.randomize_visual_color` | reset |
| Table texture | `mdp.randomize_visual_texture_material` | reset |
| Lights (intensity/color/angle) | **small custom event term** (none shipped) — still goes through the event manager, per repo convention | reset |
| Cameras (2–3, RGB+depth) | `TiledCamera` sensor | scene cfg |

### 1.4 Design constraints (decided now, so days 1–4 don't fight each other)
1. **Every range lives in one dataclass** (`RandomizationCfg` in `hearth/tasks/lift_cup/randomization.py`); event terms are *wired from* it. No inline ranges.
2. **Sampled values must be observable per episode.** Stock event terms sample internally and don't report. Day 4 adds a thin recording layer (wrapper term functions that stash sampled values into a per-env buffer readable by the week-3 recorder). Build terms with this in mind from day 1 — prefer explicit ranges we control over opaque helpers where the choice exists.
3. **Success floor:** full randomization must keep scripted-grasp success ≥50% over 20 episodes. If a new axis tanks it, narrow that axis's range rather than tuning the controller — for the demo dataset, visual diversity is the product; extreme physics diversity is not.
4. Schema stability: nothing this week may break `run_grasp.py` or the success tracker — they're week 3's backbone.

---

## 2. Step-by-step days

### Day 1 — Physics & pose randomization + robustness baseline (~4–5 hrs, instance ON)

1. Restore instance (environment.md; ~5 min — verify with a 1-episode `--fixed` run).
2. Create `hearth/tasks/lift_cup/randomization.py` with `RandomizationCfg` (all ranges, even ones not wired yet) and wire the physics set into `lift_cup_env_cfg.py`:
   - cup yaw: extend `reset_object_position` with `yaw: (-π, π)` (top-down grasp should be yaw-invariant — verify, don't assume; the handle changes the collision footprint),
   - cup scale 0.7–0.9 (startup),
   - friction 0.7–1.3 on cup + fingers, cup mass 0.2–0.5 kg.
3. Rerun the gates: 5/5 `--fixed`, then 20 randomized episodes. **Success criterion: ≥70%** (physics-only randomization shouldn't hurt much; if it does, the grasp was fragile and this is the cheapest moment to learn that).
4. Log every range + result in NOTES.md; update docs; terminate.

### Day 2 — Appearance randomization (~4–5 hrs, instance ON)

1. Download textures to NFS (+ repo copies for the small set).
2. Wire appearance terms: cup `randomize_visual_color` (HSV-ish spread, avoid near-black), table `randomize_visual_texture_material` over the texture set, custom light event term (dome intensity 1k–6k, warm↔cool color, optional secondary sphere light on/off + position).
3. Verification is *visual*: render 6–10 stills across resets (headless, `--enable_cameras`; reuse `view_scene.py` + a screenshot helper, or livestream and eyeball). Each still should look like a different kitchen counter.
4. Success criterion: 10 consecutive resets produce visibly distinct cup color / table texture / lighting, AND a 10-episode grasp run stays ≥70% (appearance must not affect physics — if it does, something's mis-wired).
5. Docs, terminate.

### Day 3 — Cameras (~4–5 hrs, instance ON)

1. Add 2 `TiledCamera`s to the scene cfg: front-diagonal and side (wrist cam is a stretch goal — skip unless ahead), RGB + `distance_to_image_plane` (depth), 256×256 to start.
2. Confirm rendering works headless with `--enable_cameras` and multi-env (`--num_envs 8`): read `camera.data.output["rgb"]` shapes, save sample PNGs of both cams × 4 envs.
3. Small extrinsics randomization (per-episode camera jitter: ±3 cm position, ±3° orientation) via a custom event term — real datasets never have perfectly repeatable cameras, and it's another recordable param.
4. Measure step-rate cost: episodes/hour with 0, 1, 2 cameras at `--num_envs 8` (goes straight into the week-4 throughput math and the writeup).
5. Success criterion: one command saves a folder of RGB+depth samples from both cameras across ≥4 randomized episodes; throughput numbers in NOTES.md.

### Day 4 — Unification + recordable params + the money shot (~4–5 hrs, instance ON)

1. Everything wired from `RandomizationCfg`; delete any stray inline ranges.
2. Sampled-value recording layer: per-env dict/buffer of what each term actually drew this episode (cup pose/scale/color, texture id, light params, friction, mass, camera jitter). Prove it: print per-episode JSON lines in `run_grasp.py`.
3. Full-randomization gates: 5/5 `--fixed` sanity, then **20 episodes ≥50%** (target 70%; narrow ranges per constraint 3 if needed).
4. `hearth/scripts/make_grid.py`: render the scene under 9 random resets → 3×3 grid → `media/week2-grid.png`. This image is the writeup's centerpiece.
5. Docs, terminate.

### Day 5 — Buffer, report, tag (~3–4 hrs, instance mostly OFF)

1. Fix whatever day 4 exposed (there's always something).
2. `week-2-report.md`: what's randomized (table of axes + ranges), success rates before/after, throughput numbers, the grid image, known issues, week-3 entry points.
3. 30–60 min study: RoboCasa365 task list (differentiation notes → NOTES.md, feeds the week-6 competitive-positioning section per the updated master plan).
4. Pre-check week 3: LeRobot features dict vs what we can now record — confirm names/shapes/fps and the video-encoding conventions (ABC-paper lesson in the master plan: follow LeRobot's chunked video conventions exactly).
5. Commit, tag `v0.2-week2`, terminate, spend log.

---

## 3. Pitfalls to expect

- **`randomize_rigid_body_scale` requires non-replicated physics** (`scene.replicate_physics=False`) — startup-mode only. Expect a startup-time cost with many envs; if it bites, randomize scale across *runs* instead of *envs* and note it.
- **Visual randomization needs the renderer**: color/texture terms require `--enable_cameras` (or GUI/livestream) to actually be visible — a headless run without cameras won't error, you just won't see it. Verify visually, not by exit code.
- **Texture terms load Replicator extensions** on first use — slow first launch is normal.
- **TiledCamera memory**: 2 cams × many envs × RGB+depth adds up on 24 GB. Start 256×256, scale resolution last.
- **Yaw + handle**: the mug handle sweeps a bigger footprint at some yaws; if yaw randomization dents success, exclude a wedge around handle-toward-approach rather than dropping yaw entirely.
- **Don't chase 100%** under full randomization. 70% with honest diversity beats 100% with a sterile scene — and week 4 *wants* 20–30% failures anyway.

## 4. Week 2 exit criteria (all must be true)

- [ ] `RandomizationCfg` is the single source of every randomization range
- [ ] One command → visually diverse episodes (cup, table, lights, cameras all varying)
- [ ] Full randomization: ≥50% success over 20 episodes (record the exact number)
- [ ] Sampled randomization params provably recordable per episode (JSON lines demo)
- [ ] 2 cameras, RGB + depth, headless, multi-env, with throughput numbers
- [ ] `media/week2-grid.png` (3×3 randomized scenes)
- [ ] `week-2-report.md` + tag `v0.2-week2` + NOTES/spend updated
