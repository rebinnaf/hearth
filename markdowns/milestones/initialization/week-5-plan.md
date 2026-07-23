---
title: Week 5 — requirements & steps
status: done
owner: hearth-team
updated: 2026-07-15
parent: initialization-plan.md
superseded_by: 
---

# Week 5 — Viewer, dataset card, scenario-as-code

> **Summary.** Week-5: the episode viewer — browse episodes, filter by params/outcome, a dataset card, and a shareable link.

**Objective:** a shareable link where a visitor can browse/filter/play episodes,
read the dataset card, and see the scenario-as-code API — the deliverable that
reframes "a dataset" as "a data factory."

**State at kickoff (2026-07-15):** viewer v1 already done (Day-1 overnight):
landing + card + stat tiles, `/browse` (filters, dual-cam player, params
table), `/stats` (live-computed distributions, validated palette). User
verdict: **good enough for the demo.** Data prep via
`hearth/scripts/build_viewer_data.py` (Mac-safe, no lerobot).

## Remaining days

### Day 2 — scenario-as-code API (~1 day, Mac only)
Wrap the existing config dataclasses in the clean public API the landing page
teases: `hearth.scene("tabletop") → .spawn("mug", scale=..., mass_kg=...) →
.randomize(lighting=..., textures=..., cameras=2) → .generate(episodes=N,
failures=0.3, format="lerobot")`. `generate()` emits the exact CLI command(s)
+ config for the instance (it does NOT need to launch cloud jobs this sprint —
printing the reproducible recipe is the honest v1). Unit-test the mapping
API→RandomizationCfg/GraspCfg. Put the *runnable* snippet at the top of
DATASET.md and the landing page.

### Day 3 — deploy: the shareable link (~half day)
Decide host with user (Vercel free tier is the default; 18 MB of clips is
fine). `next build` must pass clean; basic OG tags; check videos play from the
CDN. Exit: URL that works on a phone.

### Day 4 — 512² showcase set (instance session, ~1–2 h, <$2)
Per week-4 plan "Post-QA additions": 100 eps @ `--cam_res 512`,
`fail_frac 0.3`, plus the 512² throughput benchmark row for the timings table.
Build viewer data from it → second dataset in the viewer (dataset switcher —
small UI addition). **Also fix/document the startup-axis quantization** (scale/
mass/friction = 8 values per run — NOTES 2026-07-15): either batch-restart
generation or state "N body-variants per run" honestly on the card.

### Day 5 — buffer + WEEK5.md + tag `v0.5-week5`

## Later plans (recorded 2026-07-15, user request)

**Prompt-to-data (phase-2 headline feature):** accept a natural-language
request — "10k episodes of a red mug on dark wood, mostly rim grasps, 30%
failures near the table edge" — and generate the dataset for it. Architecture:
LLM translates the prompt into the scenario-as-code API calls (the Day-2
wrapper IS the target representation; constrained decoding against its schema),
pipeline runs it, viewer link comes back. This upgrades the pitch from "data
factory" to **data-on-request**, pairs naturally with the on-policy correction
loop in the phase-2 roadmap, and belongs in the week-6 writeup's roadmap
section + the PhD-friend conversation. Not in this sprint's scope beyond the
writeup mention.

## Week-5 exit criteria
- [ ] Shareable link live, videos play, card + stats + browse all work
- [ ] Scenario-as-code API wraps the real configs (snippet is runnable)
- [ ] 512² showcase set in the viewer
- [ ] Prompt-to-data recorded in roadmap/writeup material
- [ ] WEEK5.md + tag `v0.5-week5`
