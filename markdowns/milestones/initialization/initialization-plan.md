---
title: 6-week sprint plan (master)
status: done
owner: hearth-team
updated: 2026-07-05
parent: 
superseded_by: 
---

# Household Robot Simulation — 6-Week Trial Sprint Plan

> **Summary.** The founding sprint plan the whole project grew from: go from zero to a 10k domain-randomized Franka cup-grasp dataset in LeRobot format, with a web viewer, writeup, and video. The per-week requirement docs are its children.

**Goal:** By the end of week 6, have a clickable link showing ~10,000 domain-randomized episodes of a Franka arm grasping a cup on a kitchen tabletop, downloadable in LeRobot format, plus a 2–3 page technical writeup and a 60-second video. This is the asset that starts the team conversation.

**Who:** You, solo, ~6–8 hrs/day alongside a full-time job. Weeks 1–2 will feel slow (environment setup always is). That is normal — do not read it as a bad omen.

---

## Platform Decision: Isaac Sim + Isaac Lab from Day 1

**Decision: go directly to the industry stack.** NVIDIA Isaac Sim (simulator) + Isaac Lab (robot-learning framework on top of it).

**Why (vs. starting with MuJoCo/Genesis and porting later):**

1. **Photorealism is the product.** Your pitch is household synthetic data that transfers to the real world. The sim-to-real gap is largely a *visual* gap (lighting, textures). MuJoCo's rendering would never ship to a customer, so everything visual would be thrown away in a port. Isaac's RTX rendering is the thing labs actually want.
2. **Migration cost is real and lands at the worst time.** Porting scenes, randomization logic, and controllers to a different engine in week 7 — exactly when you want to show momentum to your PhD friend — would cost 2–4 weeks.
3. **Credibility with your audience.** Research labs and robotics startups know Isaac. "Built on Isaac Lab, exported to LeRobot format" is a sentence that needs no defending in a discovery call.
4. **Ecosystem shortcuts.** Isaac Lab ships with Franka manipulation tasks (lift/reach) you can modify instead of building from scratch, plus built-in domain randomization utilities and camera/sensor recording.

**The cost of this choice (accept it consciously):**

- **Hardware requirement:** an NVIDIA RTX GPU is mandatory. Comfortable minimum: RTX 3080/4070 with 12 GB+ VRAM (16 GB+ ideal). CPU-only or Mac will not work.
- **Steeper first week.** Isaac has a heavier install and a real learning curve (USD scene format, OmniGraph concepts). Budget for frustration in days 1–3.

**If you do NOT have an RTX GPU:**
- Preferred: rent a cloud GPU (RunPod / Lambda / AWS g5). An A10/RTX 4090 instance runs roughly $0.5–1.5/hr. At ~100 hrs of active sim work over 6 weeks, that's $50–150 — cheap vs. the migration alternative. Develop locally, run sim remotely with headless mode + streaming.
- Fallback only if cloud friction proves unbearable: Genesis (pip-installable, photorealistic ray-traced rendering, very fast). If you take this path, keep your **data schema, randomization config, and episode format engine-agnostic** (plain Python dataclasses + LeRobot export) so a later port to Isaac touches only the sim layer.

**Version note:** verify current versions on install day — as of mid-2026, Isaac Sim 4.x is pip-installable (`pip install isaacsim` extras) and Isaac Lab lives at `isaac-sim/IsaacLab` on GitHub. Follow the official Isaac Lab install docs, not blog posts (they go stale fast).

---

## The 6 Weeks at a Glance

| Week | Theme | Deliverable |
|------|-------|-------------|
| 1 | Environment running | Franka grasps a cup in a tabletop scene; video recorded; repo scaffolded |
| 2 | Domain randomization | Cup pose/size/color, textures, lighting, camera poses — all parameterized in one config |
| 3 | Data pipeline | RGB-D + proprioception + actions + success labels recorded per episode; LeRobot export working |
| 4 | Scale | 5–10k episodes generated headless & parallel; deliberate failure cases included |
| 5 | Viewer + dataset card | Web app to browse/play/filter episodes; stats page (randomization ranges, success rates, samples) |
| 6 | Polish + packaging | 2–3 page writeup, 60-sec video, (stretch) small behavior-cloning policy trained on the data with reported success rate |

**Week-6 checkpoint (the point of all this):** show it to your PhD friend with two specific asks — (1) his review of what would make the data useful to the startups he's talked to, (2) 3–5 intros for discovery calls. His response is your trust data point. Both sides deliver → have the equity/vesting conversation. He doesn't engage → you have your answer early and cheaply, and the trips idea becomes slot 1.

---

## Week 1 — Step by Step

**Objective:** a scripted, successful cup grasp with the Franka arm in Isaac Lab, recorded on video, in a version-controlled repo. Nothing more. Resist scope creep.

### Day 0 (before the week starts): Hardware & accounts — ~2–3 hrs

1. Confirm GPU: `nvidia-smi` → RTX class, 12 GB+ VRAM, recent driver (535+). No GPU → create a RunPod or Lambda account, pick an RTX 4090 / A10 template with Ubuntu 22.04.
2. OS: Ubuntu 22.04 is the safest path (Windows works but most docs/issues assume Linux).
3. Create a private GitHub repo now (e.g., `homesim`). Everything from day 1 goes in it — the repo history itself is proof-of-work for the week-6 conversation.
4. Disk: reserve 60 GB+ free (Isaac assets are large).

### Day 1: Install & verify — ~4–6 hrs (budget for pain)

1. Create a fresh conda/venv environment, Python version per current Isaac Lab docs.
2. Install Isaac Sim (pip route) following the **official Isaac Lab installation guide** end-to-end. Do not mix instructions from multiple tutorials.
3. Clone Isaac Lab, run its installer script, then run the verification example (a bare "empty scene / spawn a robot" script from their quickstart).
4. Run one of the shipped Franka examples, e.g. the lift-cube task in headless mode with video capture, to confirm rendering + physics + recording all work:
   - success criterion: you have an MP4 of a Franka doing *anything* by end of day.
5. Commit: environment files, install notes (write down every deviation you made — future-you and your teammates will need them).

**If stuck >2 hrs on one error:** search the Isaac Lab GitHub issues first; driver/version mismatches cause ~80% of install failures.

### Day 2: Study day (deliberate, time-boxed) — ~5–6 hrs

You know Python and full-stack; the gaps to close are Isaac concepts + a little manipulation theory. Time-box each item:

1. **USD (Universal Scene Description) basics — 1.5 hrs.** What prims, stages, and references are; how Isaac scenes are composed. NVIDIA's "USD in Isaac Sim" intro docs are enough. You need reading fluency, not authoring mastery.
2. **Isaac Lab architecture — 2 hrs.** Read the docs sections on: Scene/InteractiveScene, environments (ManagerBased vs Direct workflows), and the **events/randomization manager** (this is week 2's core tool — skim now so week 1 decisions don't fight it).
3. **Manipulation minimum — 1.5 hrs.** Concepts only: forward vs inverse kinematics, end-effector pose, grasp pose, differential IK controllers. Any short lecture/blog explainer suffices. You are not implementing IK — Isaac Lab ships a `DifferentialIKController` — you just need to know what you're calling.
4. **LeRobot dataset format — 30 min.** Skim the HuggingFace LeRobot repo docs: episode structure, features dict, how video/state/action streams are stored. Week 3 depends on this; knowing it now prevents schema rework.

Write a `../../initialization/notes.md` in the repo with what you learned + links. (Also useful evidence of rigor for the week-6 conversation.)

### Day 3: Your scene — ~5–6 hrs

1. Copy the shipped Franka lift-cube task into your repo as `homesim/tasks/lift_cup/` — modify a copy, never the library.
2. Replace the cube with a cup:
   - Easiest: grab a free cup/mug model (USD or OBJ→USD convert; sources: NVIDIA asset library, Objaverse) with a collision mesh.
   - Note: a cup's curved/concave geometry grasps differently than a cube — expect the default grasp pose to need adjustment.
3. Dress the set minimally: table surface with a kitchen-ish texture, a ground plane, one light. Realism polish comes in week 2 — today it just has to be *a cup on a table*.
4. Success criterion: your scene loads, physics runs, the cup rests stably on the table (no jitter/explosion — if it jitters, fix collision mesh or solver iterations before moving on).
5. Commit + screenshot into the repo.

### Day 4: Scripted grasp — ~6–8 hrs (the hard day)

1. Wire the `DifferentialIKController` (or the task's existing controller) to command end-effector poses.
2. Hard-code a grasp state machine: home → pre-grasp above cup → descend → close gripper → lift 10 cm → hold.
3. Read the cup's pose from sim state (no perception yet — scripted means privileged state access; that's correct for data generation).
4. Define success programmatically: cup's z-height > threshold while gripper closed for N steps. You'll reuse this exact function as the episode label in week 3.
5. Iterate on grasp offsets until you get a repeatable success from the default cup position.
6. Success criterion: 5 consecutive successful grasps from the same start state.

### Day 5: First variation + recording — ~4–5 hrs

1. Randomize the cup's start position within a small tabletop region (this is a toe-dip into week 2 — use Isaac Lab's event manager, not custom code, so week 2 builds on the right foundation).
2. Run 20 episodes; log success/failure counts. Anything ≥ 50% success is fine for now — grasp robustness improves later.
3. Record a clean video of 3–4 successful grasps from a nice camera angle.
4. Write `week-1-report.md`: what works, current success rate, known issues, next steps.
5. Commit and tag `v0.1-week1`.

### Week 1 pitfalls to expect

- **Install/version hell (days 1–2).** Pin versions; write everything down; prefer official docs over tutorials.
- **Physics explosions** with imported meshes → almost always a bad collision mesh; use convex decomposition or a simplified collider.
- **Headless vs GUI confusion** — develop with GUI locally, but make sure every script also runs `--headless` from day 1; week 4's scaling depends on it.
- **Scope creep** — no pouring, no cloth, no fancy kitchen this week. A boring, reliable cup grasp is the win.

### Week 1 exit criteria (all must be true)

- [ ] Isaac Lab example runs on your machine/cloud box
- [ ] Custom scene: Franka + table + cup, physics stable
- [ ] Scripted grasp ≥ 50% success over 20 randomized-position episodes
- [ ] Programmatic success-detection function exists
- [ ] Video recorded; repo tagged `v0.1-week1` with NOTES.md + WEEK1.md

---

## Weeks 2–6 in Detail (summary level)

**Week 2 — Domain randomization.** One YAML/dataclass config controlling: cup position/rotation/scale/color/material, table texture, light count/color/intensity, camera intrinsics+extrinsics (2–3 viewpoints), physics params (friction, mass). Use Isaac Lab's events manager. Exit: a single command generates visually diverse episodes; a 3×3 grid image of randomized scenes for the eventual writeup.

**Week 3 — Data pipeline.** Per-episode recording: RGB (2+ cams), depth, joint positions/velocities, gripper state, EE pose, actions, success label, randomization params (store these! customers filter on them). Export to LeRobot format; verify by loading the dataset with LeRobot's own loader and visualizer. Exit: a 100-episode dataset that round-trips through LeRobot tooling.

**Week 4 — Scale.** Headless, multi-environment (Isaac Lab vectorized envs) generation; target 5–10k episodes. Include ~20–30% deliberate failures (offset grasps, slips) — labs want failure data. Track generation throughput (episodes/hour) — that number goes in the writeup; it *is* your product's economics. **Storage lesson from the ABC paper:** at scale, video decoding becomes the dominant cost in customers' training pipelines — encode camera streams in short chunks / training-friendly settings (follow LeRobot's video conventions exactly, don't invent your own) and document decode throughput on the dataset card. Exit: 10k-episode dataset + generation-cost figure.

**Week 5 — Viewer + dataset card + scenario-as-code teaser.** Your home turf: web app (Next.js or similar) to browse episodes, play videos, filter by randomization params and success. Dataset card page: stats, ranges, sample grid, format docs, download. **New (Bifrost lesson):** the winning UX in this market is scenario-as-code — a tiny Python API where a customer writes ~8 lines (`spawn("mug")`, `randomize(lighting=...)`, `generate(episodes=10_000)`) and gets labeled data back. You already have this logic in your config dataclasses; spend ~1 day wrapping it in a clean public-facing API and put that code snippet at the top of the dataset card. It reframes the deliverable from "a dataset" to "a data factory" — much stronger for both investors and the PhD conversation. Exit: shareable link + the API snippet.

**Week 6 — Packaging + checkpoint.** 2–3 page technical writeup (problem, pipeline, randomization space, dataset stats, generation economics, roadmap). 60-second video. Stretch: train a small BC policy (LeRobot's ACT or diffusion policy examples) on your data, report in-sim success rate — even a modest number proves you understand the full loop; log **validation action error** during training (ABC found it's the best cheap offline predictor of policy quality — cite that when you report it). The writeup must now include two sections it didn't before:

- **Competitive positioning (investors will ask):** ABC = 3,500 hrs of real teleop data, sim used only as evaluator → *we make sim the generator, not the evaluator; our cost scales with GPU-hours, not human-hours* (GR00T's 88-real-hrs + 780k-synthetic-trajectories result is the supporting citation). Bifrost = perception data (images+labels) for outdoor/industrial verticals → *we produce manipulation episodes (actions, not just pixels) for household environments.* One paragraph each, no fear, no dismissiveness.
- **Phase-2 roadmap — on-policy correction as a service (MOPD-inspired):** static datasets commoditize; the durable product is a correction loop — customer's policy rolls out in our household environments, privileged scripted experts relabel every state it visits (DAgger-style, dense per-step supervision), customer gets back exactly the data their policy lacks. Impossible to scale with human teleoperators, nearly free in sim — this is the moat slide. It is also the recruitment pitch for the PhD: "how do we build recovery-capable sim experts for deformables?" is a genuine research problem in his wheelhouse.

Then: the meeting with your PhD friend, with three asks — (1) his review of what would make the data useful to the startups he's talked to, (2) 3–5 lab intros, (3) his take on the phase-2 correction-loop research problem.

---

## Budget & Time Reality

- **Compute:** $0 if you own an RTX GPU; else ~$50–200 cloud for the 6 weeks. Week-4 bulk generation is the main spend.
- **Assets:** free tiers (Objaverse, NVIDIA assets) are enough for the sprint.
- **Your time:** ~150–250 hrs total. At 6–8 hrs/day this fits, but treat it as sprint pace, not permanent pace — if the checkpoint succeeds, the follow-up conversation must include who goes full-time and when.
- **IP hygiene (do in week 1, takes 30 min):** no employer hardware, no employer hours, no employer code — for you *and* especially for your PhD friend given the idea originated while he's employed at a startup. Ask him to check his invention-assignment clause now, not at fundraising due diligence.

## Sequencing Beyond the Sprint (agreed roadmap)

1. **Rigid grasping (this sprint)** — proves the pipeline.
2. **External benchmark credibility (month 2)** — evaluate policies trained on our data in established third-party environments (ABC-Sim's mug/dishrack tasks, LIBERO, RoboCasa — MuJoCo-based, so this is a policy-evaluation port, not a pipeline port; Bifrost's Manifold harness may make this trivial once open-sourced). "Trained on our synthetic data, scored on their benchmark" beats any self-defined metric.
3. **Pouring water (months 2–3)** — fluid sim; heavier compute; spectacular demos. Isaac/Warp particle-based fluids or SPH; validate visual plausibility before physical fidelity.
4. **Cloth handling & packing (months 3–6)** — deformables; the hardest and least-served category, hence the moat (validated by ABC: folding was their single largest data category at 883 hrs). This is where the PhD's depth becomes essential — a good forcing function for the commitment conversation.
5. **On-policy correction loop (phase 2, post-sprint)** — the MOPD-inspired product: customers plug policies into our environments, privileged experts generate dense corrective supervision on the states their policy actually visits. Recurring usage instead of one-time downloads; the answer to free static datasets.
