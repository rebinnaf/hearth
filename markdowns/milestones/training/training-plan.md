---
title: Plan 2 — training & verification
status: deferred
owner: hearth-team
updated: 2026-07-18
parent: 
superseded_by: 
---

# Plan 2 — Training & Verification: Prove the Data Has Value

> **Summary.** Phase-2 plan: train and verify a policy (e.g. behavior cloning) on the generated datasets to close the loop. Deferred to a separate team member.

**Goal:** produce the evidence that policies trained on our synthetic data work — the charts that make the datasets sellable and, eventually, the company fundable.

**Principle:** this plan is the *quality gate* for Plan 1. A dataset isn't "done" when generated; it's done when a policy trained on it clears the bar below. Run Experiment 1 on the existing grasp data **before** investing heavily in new tasks — if training exposes pipeline bugs (it usually does), better to find them before tripling the catalog. Expect the first training run to fail for boring reasons (frame alignment, normalization, action space mismatch) — that is the gate working, not bad luck.

---

## Stack

- **LeRobot** training recipes — start with **ACT**, add **Diffusion Policy** as the second architecture. Both have documented configs; do not invent architectures. (Optional later: fine-tune a small open VLA — impressive but heavier; only after ACT works.)
- Hardware: single cloud GPU (the 4090/A10 you already rent) is enough for ACT-scale models; your local 1080 can run dataset visualization and small evals.
- Log **validation action error** throughout — the cheapest reliable offline proxy for policy quality (per the ABC paper's findings; cite them when you report it).

## Experiment ladder (each produces one chart)

**E1 — Sanity: can our data train anything?**
Train ACT on the refreshed 10k grasp dataset → evaluate in-sim on *held-out randomization seeds* (same distribution, unseen episodes). Bar: ≥ 70% success. Chart: success vs training steps.
*If it fails:* debug data (audits, alignment) before touching hyperparameters — data bugs are 5× more likely than tuning issues at this stage.

**E2 — Generalization: does diversity pay?**
Same architecture, three training sets: narrow randomization / full randomization / full + failures. Evaluate all on a *harder* held-out distribution (novel cup assets, unseen lighting). Chart: 3-bar comparison. This chart is the sales argument for *why buy diverse synthetic data* — it sells Part A of Plan 1.

**E3 — Scaling: how much data is enough?**
Train on 1k / 3k / 10k / (30k if cheap) episodes. Chart: success vs dataset size (log-x). If the curve is still rising at 10k, that slope is literally the product pitch: "more of our data = better policies, and we generate more for $X."

**E4 — The external credibility shot (the one that matters most):**
Take a policy/benchmark the community already trusts and show our data improving it. Two candidate designs, pick one after a feasibility check:
 (a) Co-training: public baseline trained on its own benchmark data vs. same + our synthetic episodes (retargeted to the benchmark's embodiment/format) — report the delta on *their* eval.
 (b) Cross-sim eval: train on our data, evaluate in an established third-party environment (ABC-Sim mug tasks / LIBERO-style MuJoCo suites); requires an embodiment/observation bridge — scope it honestly before committing (this is the technically riskiest item in all three plans; timebox the feasibility check to 3–4 days).
Bar for "really valuable": any statistically honest improvement on an external benchmark, however modest. Chart: before/after with error bars (≥ 3 seeds — never report single-seed results).

**E5 (per new task, repeat E1):** pouring and chopping each get a sanity-training run as their release gate. Pouring's dense progress labels enable a bonus experiment: sparse- vs dense-reward-style supervision — a nice technical-report section that shows off a synthetic-only capability.

## Evaluation protocol (fixed once, reused everywhere)

- 100 eval episodes minimum per condition, fixed seed list, 3 training seeds → mean ± std.
- Report success rate *and* progress metrics (lift height achieved, % poured, pieces cut).
- Keep an eval-config file in the repo; every chart in every report/deck must be reproducible from one command. Credibility with researcher-customers depends on this hygiene more than on the numbers themselves.

## Outputs

1. **Internal:** the quality gate wired into Plan 1's release process.
2. **External:** a technical report (arXiv) built from charts E1–E4 + Plan 1's dataset cards — this doubles as the paper path and the marketing asset.
3. **The one-liner** the whole plan aims at: *"Policies trained on our synthetic household data improve [known benchmark/baseline] by X% at $Y per 1k episodes."* When that sentence is true and reproducible, you have the "really valuable thing" — and that's the moment to restart the company/equity conversation.

**Effort estimate:** E1 ~1 week (mostly plumbing), E2+E3 ~1–2 weeks (compute-bound, runs overnight), E4 ~2–4 weeks including the feasibility check (the least AI-accelerable, most judgment-bound work in all three plans — budget accordingly and don't be discouraged by slow weeks). GPU budget: roughly $100–300 total at current cloud prices.
