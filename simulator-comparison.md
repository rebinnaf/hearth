# Simulator Comparison — Is Isaac Sim the Right Choice?

*Written 2026-07-03, before committing to the cloud GPU rental. Question: for generating photorealistic, domain-randomized household manipulation data (Franka + cup, LeRobot export, sellable to robotics labs), is Isaac Sim + Isaac Lab still the right platform, or should we use an alternative?*

---

## The candidates

### 1. Isaac Sim + Isaac Lab (current plan)

NVIDIA's industry stack: Omniverse RTX renderer + PhysX, with Isaac Lab as the robot-learning framework on top.

**Pros**
- **Best-in-class photorealistic rendering** (RTX path tracing). Our product *is* the visuals — this is the core differentiator.
- **Industry credibility.** "Built on Isaac Lab" needs no defending in a discovery call with labs/startups. It's what they use.
- Ships **Franka lift/reach tasks** we can copy, a built-in **event/randomization manager** (week 2's core tool), camera/sensor recording, vectorized environments for scaling (week 4).
- USD scene format = compatible with the broader Omniverse asset ecosystem (kitchens, props).
- Newton physics backend is landing in Isaac Lab 3.0 — the stack is converging with, not diverging from, the rest of the field.

**Cons**
- Heaviest install; RTX GPU mandatory (→ cloud rental, ~$0.49/hr for an A6000).
- Steepest learning curve (USD, OmniGraph, manager-based envs).
- Slower raw simulation throughput than the GPU-parallel newcomers; rendering at photoreal quality is the bottleneck for bulk generation.
- Version churn between releases; docs/tutorials go stale.

### 2. ManiSkill3 (SAPIEN) — the strongest challenger

GPU-parallelized manipulation-focused simulator from UCSD/Hillbot. Pip-installable.

**Pros**
- **Built exactly for our workload**: parallel visual data collection at 30,000+ FPS RGB-D+segmentation on a single 4090 — 10–100× Isaac's rendering throughput at comparable VRAM ([paper](https://arxiv.org/abs/2410.00425)).
- Heterogeneous parallel sims (every env a different scene/objects) — tailor-made for domain randomization at scale.
- Pip install in minutes; runs on non-RTX GPUs too; much gentler learning curve.
- Ray-tracing shader available for photoreal stills/videos.
- Solid research credibility (ManiSkill benchmark lineage), Franka support, LeRobot-friendly community tooling.

**Cons**
- Photorealism ceiling below Omniverse RTX: the fast parallel renderer is rasterized; ray-traced mode is for beauty shots, not bulk throughput. The "photoreal at scale" story is weaker.
- Smaller asset/scene ecosystem than Omniverse (no USD kitchen libraries).
- Less name recognition with *industry* buyers than NVIDIA's stack (fine with academics).
- v3 still labeled beta; smaller team behind it.

### 3. Genesis

The "100M FPS" unified physics engine (rigid + soft + fluid in one API), now backed by the Genesis AI company (raised big, launched Genesis World 1.0 in June 2026 with the Nyx photoreal renderer).

**Pros**
- Extremely fast rigid-body sim (43M FPS Franka scene on a 4090, per their benchmarks).
- Unified deformables/fluids API — directly relevant to our months-2–6 roadmap (pouring, cloth).
- Pip install, runs anywhere, pretty renderer.

**Cons**
- **Young and churning.** Open-source engine vs. commercial platform (Genesis World) split is still shaking out; docs and APIs move fast; community reports gaps between benchmark claims and real end-to-end workflows.
- Rendering pipeline (Nyx) is new and unproven for bulk dataset generation.
- Betting a 6-week credibility sprint on a platform that itself pivoted a month ago is risk we don't need.
- **Kept as the designated fallback** (per the original plan) if Isaac cloud friction proves unbearable.

### 4. MuJoCo (+ MJX / MuJoCo-Warp) + RoboCasa

The physics gold standard, now GPU-accelerated; RoboCasa/RoboCasa365 layers 2,500+ kitchen scenes and 365 household tasks on top of it.

**Pros**
- Best-validated contact physics; the default in RL research.
- **RoboCasa365 is a warning shot**: 2,500 kitchen scenes, 1,600+ hrs of synthetic demos, free — this is adjacent to our product and worth studying for scene/task design ideas.
- Trivial install, tiny footprint, huge community.

**Cons**
- **Rendering is the dealbreaker**: rasterized, game-quality visuals. The sim-to-real gap we're selling against is visual; MuJoCo output wouldn't ship to a customer.
- RoboCasa's existence also means "MuJoCo-quality kitchen data" is already free — our differentiation must be visual fidelity + deformables, which MuJoCo can't carry.

### 5. Newton (NVIDIA + DeepMind + Disney, Linux Foundation)

New open-source GPU physics engine (1.0 GA at GTC 2026), with solvers for rigid bodies, cloth, and deformables. Not a simulator per se — a physics backend.

- **Not adoptable today**: Isaac Lab 3.0 integration is experimental (limited RL examples, many features unsupported).
- **Strategically important for us**: it slots into Isaac Lab as a swappable backend, and its deformable solvers (cloth, cables) map onto our months-3–6 moat. Staying on Isaac Lab means we inherit Newton when it matures. Another point *for* the Isaac stack.

### 6. Briefly considered and dismissed

- **PyBullet** — legacy; poor rendering; community migrated to MuJoCo/Isaac.
- **Gazebo / CoppeliaSim** — robotics *engineering* tools (ROS integration, controllers); wrong shape for photoreal data generation.
- **Habitat / AI2-THOR** — household *navigation*/embodied-AI sims; weak manipulation physics.
- **Unreal/Unity-based pipelines** — maximum visual quality but no robot-learning framework; we'd build everything (IK, randomization managers, recording) from scratch.

---

## Head-to-head on what matters for *this* product

| Criterion (weighted for our case) | Isaac Sim + Lab | ManiSkill3 | Genesis | MuJoCo+RoboCasa |
|---|---|---|---|---|
| Photorealism (the product) | ★★★★★ | ★★★☆ | ★★★☆ (unproven) | ★☆ |
| Buyer credibility (labs/startups) | ★★★★★ | ★★★☆ | ★★☆ | ★★★☆ (research only) |
| Manipulation tooling out of the box | ★★★★☆ | ★★★★★ | ★★★☆ | ★★★☆ |
| Domain randomization support | ★★★★☆ | ★★★★☆ | ★★★☆ | ★★★☆ |
| Bulk generation throughput | ★★★☆ | ★★★★★ | ★★★★★ | ★★★★☆ |
| Install & learning curve | ★★☆ | ★★★★★ | ★★★★☆ | ★★★★★ |
| Deformables/fluids roadmap (months 2–6) | ★★★★☆ (Newton incoming) | ★★☆ | ★★★★★ | ★★☆ |
| Ecosystem stability over 6 weeks | ★★★★☆ | ★★★★☆ | ★★☆ | ★★★★★ |

## Recommendation: stay on Isaac Sim + Isaac Lab

The original plan's reasoning survives the check. Two of the three "costs" of Isaac have already been paid or priced in: the RTX hardware requirement is solved (A6000 rental at $0.49/hr), and the install pain is budgeted (Day 1). What's left is the learning curve — real, but it buys the two things the business case runs on: **rendering quality customers will pay for** and **a platform name buyers already trust**. Newton's arrival inside Isaac Lab strengthens the pick further, since it derisks the deformables roadmap that is supposed to become our moat.

**Fallback ladder** (only if Isaac proves unworkable after a genuine Day-1–3 attempt):
1. **ManiSkill3** — new first fallback, displacing Genesis: manipulation-native, massive throughput, pip-installable, credible. Weaker photorealism story, but a working dataset on ManiSkill beats a broken pipeline on Isaac.
2. **Genesis** — watch, don't bet. Re-evaluate for the pouring/cloth phase (months 2+), where its unified solver could shine once World 1.0 stabilizes.

**Insurance policy regardless of engine** (already in the plan, reaffirmed): keep the data schema, randomization config, and episode format engine-agnostic — plain Python dataclasses + LeRobot export — so the sim layer stays swappable.

**One action item from this research:** study [RoboCasa365](https://github.com/robocasa/robocasa)'s task list and scene structure during week 2 — it's the closest free alternative to what we're selling, and our differentiation (visual fidelity now, deformables later) must be crisp against it.

## Sources

- [Isaac Sim requirements](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/requirements.html) · [Newton integration in Isaac Lab (experimental)](https://isaac-sim.github.io/IsaacLab/main/source/experimental-features/newton-physics-integration/index.html)
- [ManiSkill3 paper](https://arxiv.org/abs/2410.00425) · [ManiSkill GitHub](https://github.com/haosulab/ManiSkill)
- [Genesis World 1.0 announcement](https://www.genesis.ai/blog/the-role-of-simulation-in-scalable-robotics-genesis-world-10-and-the-path-forward) · [Genesis AI platform launch coverage](https://roboticsandautomationnews.com/2026/06/04/genesis-ai-launches-simulation-platform-to-accelerate-robotics-development/102243/)
- [Newton physics engine (NVIDIA)](https://developer.nvidia.com/newton-physics) · [Linux Foundation announcement](https://www.linuxjournal.com/content/linux-foundation-welcomes-newton-next-open-physics-engine-robotics)
- [RoboCasa GitHub](https://github.com/robocasa/robocasa) · [RoboCasa365 paper](https://arxiv.org/html/2603.04356v1)
