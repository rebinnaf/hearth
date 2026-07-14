# hearth — photorealistic synthetic training data for household manipulation

*Technical writeup, v1 (sprint weeks 1–5). Companion artifacts: episode
viewer (shareable link), 5,100-episode LeRobot dataset, 60-second video.*

## The problem

Robot-learning teams are data-starved. Real teleoperation data costs
human-hours — the field's flagship household dataset took 3,500 hours of paid
teleoperation to collect. Simulation promises data that costs GPU-hours
instead, but only if two hard problems are solved: **visual transfer** (sim
images must look real enough that pixels-to-action policies survive the jump)
and **useful labeling** (a pile of videos is not a training set).

hearth generates photorealistic, fully-labeled manipulation episodes on
demand: RTX-path-traced rendering (Isaac Sim), scripted experts with
privileged state, LeRobot-v3-native export, and — the differentiator — **the
complete randomization record shipped per episode**, so customers filter and
slice by the world itself, not just the outcome.

## What exists today (5 weeks, one person, ~$25 of cloud)

A Franka Panda grasps a domain-randomized cup on a tabletop:

- **5,100 episodes / 2.04 M frames** across two LeRobot-v3 datasets (100-ep
  demo + 5k production), 2 RGB cameras @ 50 fps, 16-d proprioception, 8-d
  absolute-EE-pose actions from a scripted expert (observations are strictly
  non-privileged).
- **10 randomization axes, all recorded per episode**: cup spawn/yaw/scale/
  mass/color, contact friction, 8 table materials, key-light intensity/
  temperature/position, per-camera pose jitter. `params.parquet` keys every
  axis by episode index — "show me failures on dark wood with heavy cups" is
  one pandas line.
- **35% deliberately-failed episodes, labeled** — offset grasps, early
  releases, shallow descents, each with its injection parameters recorded.
  Labs ask for failure data; scripted experts make it free.
- **Verified end-to-end**: obs/action alignment proven on causal witnesses
  (the off-by-one that silently kills IL datasets is ruled out
  quantitatively); exhaustive video packet scans; the dataset round-trips
  LeRobot's own loader and visualizer at 1,390 frames/s shuffled decode.
- **A browsable storefront**: episode viewer with filters over every
  randomization axis, per-episode dual-camera playback, live statistics, and
  the dataset card.

## Generation economics (the number that matters)

| | |
|---|---|
| Recording throughput | **1,302 episodes/hour** on one $0.75/hr A10 — with recording enabled (the pipeline's recording tax measured ≈ 0%) |
| Conversion | parallelized shards + official LeRobot aggregation, ~1,000 eps/hr on 30 vCPUs, interleaved with generation |
| End-to-end | 5,000 episodes in ~7.5 h wall-clock unattended |
| **Cost** | **≈ $1.40 per 1,000 episodes** all-in |

Cost scales with GPU-hours, not human-hours. The supporting external evidence
that synthetic scale works: NVIDIA's GR00T result — 88 real hours + 780k
synthetic trajectories — is the regime this pipeline is built for.

## Competitive positioning

**vs. real-teleop data vendors (ABC-class):** their 3,500 hours of teleop is
real-world ground truth, and sim appears in their stack only as an evaluator.
We invert that: sim is the *generator*; our marginal episode costs fractions
of a cent, includes dense failure data no teleoperator produces on purpose,
and ships with a reproducible world-recipe per episode.

**vs. synthetic perception-data vendors (Bifrost-class):** they produce
images + labels for detection/segmentation in outdoor and industrial
verticals. We produce *manipulation episodes* — actions, proprioception, and
outcomes, not just pixels — for household environments, in the format policy
training actually consumes (LeRobot).

**vs. open benchmarks (RoboCasa365):** an excellent free MuJoCo benchmark —
breadth-first, 365 tasks. Its known weak point is exactly our platform bet:
photorealism. It also exposes no per-episode randomization record, and a fixed
benchmark can't generate a customer's own scene/object/task on request. We
treat it as an evaluation target, not a competitor: "trained on hearth data,
scored on their benchmark" is the month-2 credibility plan.

## Roadmap

1. **Scenario-as-code → data-on-request.** The generation API is already
   config-as-code; next is the thin public wrapper
   (`scene.spawn("mug"); scene.generate(episodes=10_000, failures=0.3)`), and
   then the headline feature: **prompt-to-data** — a natural-language request
   ("10k episodes, red mug, dark wood, failures near the table edge")
   compiled by an LLM into that same API, returning a dataset link. Static
   datasets commoditize; a data faucet doesn't.
2. **Grasp realism next step:** rim/handle grasps for full-size mugs (current
   sets body-pinch a scale-reduced cup — honest limitation, documented on the
   card), wider per-run body-variant diversity.
3. **External benchmark validation (month 2):** train LeRobot ACT/diffusion
   policies on hearth data; report in-sim success and validation action error
   (the best cheap offline predictor of policy quality); then evaluate on
   third-party environments (LIBERO, RoboCasa).
4. **Categories that build the moat (months 2–6):** pouring (fluids), then
   cloth/deformables — the hardest, least-served, highest-demand category
   (the flagship teleop dataset's single largest category was folding, at
   ~25% of all hours).
5. **Phase 2 — on-policy correction as a service:** the durable product. A
   customer's policy rolls out in our environments; privileged scripted
   experts relabel every state it actually visits (DAgger-style dense
   supervision); the customer gets back exactly the data their policy lacks.
   Impossible to scale with human teleoperators, nearly free in sim —
   recurring usage instead of one-time downloads.

## Reproducibility & engineering notes

Isaac Sim 5.1 + Isaac Lab 2.3.2 (pinned), two-stage pipeline (sim process
records lightweight intermediates; a separate environment writes LeRobot v3 —
forced by dependency conflicts, kept because it decouples sim throughput from
encode cost), every result in this document is reproducible from the repo's
per-week reports (WEEK1–4.md), living NOTES (attempt logs, phase timings,
spend ledger), and tagged milestones (`v0.1`–`v0.4`).
