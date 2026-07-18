# Improvements roadmap — post-sprint backlog

Consolidated 2026-07-15 (sprint weeks 1–5 done, week-6 writeup drafted).
Ordered by horizon; each item names its cost and what it unblocks.

## A. Before the checkpoint demo (days, cheap)

| # | Item | Cost | Why / unblocks |
|---|------|------|----------------|
| A1 | **Deploy viewer** (Vercel default) → shareable link | ½ day, $0 | the week-5 exit criterion; the link IS the demo |
| A2 | **60-second video** (week-6 deliverable) | 1 instance session (~$2) | livestream/viewport captures + viewer screen-recording; cut on the Mac |
| A3 | **512² showcase set** (100 eps) + 512² throughput benchmark | same session as A2, <$2 | pretty episodes for viewer/video; second dataset in the viewer (needs small dataset-switcher UI) |
| A4 | **Scenario-as-code API wrapper** (`hearth.scene(...)`) | 1 day, Mac | makes the landing-page snippet runnable; target representation for C1 |
| A5 | WEEK5.md + WEEK6.md, tags `v0.5`/`v0.6`, spend ledger close-out | hours | sprint hygiene |

## B. Data-quality improvements (next generation runs)

| # | Item | Cost | Why |
|---|------|------|-----|
| B1 | **Startup-axis quantization fix**: cup scale/mass/friction sample once per env per run → any run has only `num_envs` body-variants (found via our own stats page, NOTES 2026-07-15). Batch-restart generation (e.g., 10×500 eps) or re-fire startup terms; else document "N body-variants/run" on the card | investigation ½ day | diversity claims must be honest; matters before any 10k-scale writeup number |
| B2 | **Rim/handle grasp** for full-size mugs; un-cap the scale range | 1–2 days tuning | kills the "toy mug" realism critique (user QA, dataset-card limitation) |
| B3 | 10k top-up (`fail_frac 0.3`, early-release ≤1.0 s already in) | ~$8 Lambda / ~$5 RunPod overnight | headline number, only if a conversation needs it |
| B4 | RunPod A6000 trial (retry card first) — try 16 envs | ½ day timeboxed | −35% $/hr + possibly 2× envs on 48 GB VRAM |
| B5 | Profile the single-converter 60 eps/hr floor (per-episode stats compute suspect) | ½ day | conversion is the scale bottleneck; 2× here halves big-run wall time |
| B6 | Camera-frame hygiene: neighbor env's table edge visible at top of frame | minor | raise camera pitch or spacing; cosmetic |
| B7 | Depth as a shipped premium stream (capture path already works) | design decision | product option; +104 MB/ep float16 |

## C. Product bets (month 2+)

| # | Item | Why |
|---|------|-----|
| C1 | **Prompt-to-data** (user idea 2026-07-15): natural-language request → LLM compiles to the A4 API → pipeline runs → viewer link back. "Data factory" becomes **data-on-request** | the demo that closes deals; phase-2 headline |
| C2 | **BC policy proof** (week-6 stretch): LeRobot ACT on the 5k set; report in-sim success + validation action error | proves the full loop; needs a GPU day |
| C3 | External-benchmark credibility: policies trained on hearth data, scored on LIBERO / RoboCasa | "their benchmark, our data" beats any self-defined metric |
| C4 | Pouring (fluids) → cloth/deformables | the moat categories; PhD-friend's wheelhouse; forcing function for the commitment conversation |
| C5 | On-policy correction loop (phase 2, MOPD-inspired) | recurring-revenue product; recruitment pitch |

## D. Realism track (added 2026-07-15, user priority)

The current scene's biggest visual tell is the background (table in a gray
void over a grid floor), not the objects. Ladder, cheapest-first — rungs 1–2a
are one "realism sprint" right after the checkpoint:

| # | Item | Source / tool | Notes |
|---|------|--------------|-------|
| D1 | **Kitchen HDRI domes** — 360° HDRI as background + light source, randomized per episode (recorded in PARAMS like every axis) | **Poly Haven** (CC0 — commercially clean even for *sold* datasets; free API, pull ~30–40 indoor/kitchen @ 4k to NFS) + ambientCG | biggest visual jump per dollar; dim synthetic dome, keep randomized key light. **LDR generated panoramas (Skybox AI etc.) are backdrop-only — weak as light; licensing per service** |
| D2a | **Table clutter/distractors** — plates, bowls, utensils, randomized presence/pose | YCB, Objaverse | also makes the task honestly harder; big DR win |
| D2b | **Full PBR table materials** (normal/roughness, not just diffuse JPGs) | ambientCG (already our texture source) | cheap upgrade to existing term |
| D2c | Camera imaging effects: sensor noise, motion blur, exposure jitter | Isaac render settings | cheap; helps sim-to-real. **Plan-1A status (2026-07-18): deliberately deferred — cfg knobs declared unwired (`RandomizationCfg.cam_noise_std` / `cam_exposure_ev`); wire when Plan 2 shows a transfer gap** |
| D3 | **Hero 3D kitchen scene** (real geometry: occlusion, depth, counters the arm can hit) | NVIDIA Isaac environment assets; archviz USD packs | for the next demo cycle; tabletop rig placed inside |
| D4 | **Procedural interiors at scale** | **Infinigen Indoors** (open source), ProcTHOR-style | scene-level randomization; the natural backend for prompt-to-data (C1) scene knobs. Home-design apps (Planner 5D etc.) evaluated and rejected: proprietary exports, no physics/semantics, murky training-data licensing — their strength (renders) we already have; their content role is what D4 tools do natively |
| D5 | Diffusion "real-ification" of rendered frames | research watch | temporal flicker + any pixel shift breaks our verified obs/action alignment — watch, don't bet |

## Suggested order

**Reordered 2026-07-15 (user decision): deploy + further datasets ON HOLD
until the data looks realistic.** New order:

1. **Realism sprint** (D1 HDRI domes + D2a clutter + D2b PBR materials + D2c
   camera effects; fold in B1 startup-axis fix while touching generation) —
   1–2 instance sessions.
2. Regenerate the demo + production sets in the realistic scene (this
   supersedes the current 100-ep/5k sets as the *shown* data; keep the old
   ones for the pipeline-progress story).
3. Then the held items: A2+A3 (video + 512² showcase + failure subset for the
   viewer) → A1 deploy → A5 reports/tags → **checkpoint meeting**.
4. Post-checkpoint: B2 rim grasp → A4 API → C2 BC proof → C1 prompt-to-data.
   B4 (RunPod) before any bulk regeneration; D3/D4 per demo cycles.
