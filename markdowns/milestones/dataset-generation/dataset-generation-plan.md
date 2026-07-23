---
title: Plan 1 — dataset generation
status: active
owner: hearth-team
updated: 2026-07-18
parent: 
superseded_by: 
---

# Plan 1 — Dataset Generation: Quality + New Tasks

> **Summary.** Phase-2 plan (after the sprint): raise dataset quality and expand the generation catalog beyond lifting. Its children are the per-task plans — Part-A quality/audits (plan1a), the cup registry + righting task (plan-a2), and the pouring task (plan-b).

**Goal:** Evolve from "one grasping dataset" to a small catalog of high-quality, diverse household manipulation datasets: **grasp → right a tipped cup → pour → chop**, each with documented quality metrics.

**Guiding rule:** quality is defined by whether policies train well on the data (Plan 2 is the judge), not by how pretty renders look. Every quality investment here should map to a measurable training outcome there.

---

## Part A — Quality upgrades to the existing pipeline (applies to all tasks)

Ordered by training-impact per effort:

1. **Label & data audits (highest value, lowest effort).** Automated per-episode checks: success label consistency (re-verify with independent criteria), camera frames non-black/non-frozen, action-observation time alignment, no NaN/teleport frames. Reject episodes failing any check; report rejection rate on the dataset card. One silent labeling bug poisons an entire training run — this is insurance for Plan 2.
2. **Diversity you can measure.** Move from "randomized" to "coverage-tracked": log the randomization vector per episode (already doing), then publish coverage histograms (object poses, scales, materials, lighting, camera extrinsics). Add: cup/container variety from the **procedural cup registry** (see Part A2), distractor objects on the table (2–5 random items), tablecloth/no-tablecloth, 3+ kitchen backdrops.
3. **Trajectory diversity.** One scripted strategy per task = policies that overfit to one motion style. Add per-task strategy variants (e.g., grasp: side vs top-down vs handle; approach speed jitter; pause injection). Cheap in sim, large effect on learned robustness.
4. **Deliberate failure taxonomy.** Keep 20–30% failures, but now *categorized* (slip, miss, collision, spill) in metadata — customers filter by these, and Plan 2 can test whether failure-aware training helps.
5. **Camera realism pass.** Sensor noise, slight extrinsics jitter per episode, exposure variation. Defer neural post-processing (diffusion augmentation) to later — note it on the roadmap, don't build now.

**Exit criteria for Part A:** regenerated grasp dataset (10k episodes) passing all audits, with coverage histograms on the dataset card. This refreshed dataset is Plan 2's first input.

---

## Part A2 — First new task: Cup righting (make a tipped cup upright)

**Why this comes first:** it's the perfect difficulty step. Pure rigid-body physics — zero new simulation machinery, reuses the existing cup assets, scene, and grasp controller — yet it adds the one skill plain grasping lacks: **reorientation** (grasp an object lying on its side, rotate it in-hand via the wrist, place it base-down). That's a genuinely harder manipulation problem than pick-and-lift, it's a *prerequisite state for pouring* (the source cup must be upright before any pour), and it doubles as **recovery data** — "cup got knocked over → fix it" — which feeds directly into the phase-2 correction-loop story. Estimated at your pace: under a week.

**Asset sub-pipeline — procedural cup generation (build this first, ~2–3 days):**

Cups are solids of revolution — a 2D profile spun around an axis — so generate them from parameters instead of hunting for models. One headless Blender script (`blender --background --python gen_cups.py`) per cup:

1. **Sample a parameter vector** (this *is* the cup, and it goes into episode metadata): height 6–14 cm, base radius 2.5–4.5 cm, top radius 3.0–5.5 cm (taper), wall bulge (straight/convex/concave profile), wall thickness 2–5 mm, handle present (p≈0.6) + handle size, material density 800–2500 kg/m³ (plastic → ceramic/glass).
2. **Build the mesh:** lathe the profile curve (screw/spin modifier or direct vertex construction), boolean-add a torus-section handle, export USD.
3. **Physics, per cup — never shared across scaled variants:** collision mesh via **convex decomposition (CoACD, or VHACD)** — the cavity and handle dominate how a cup rolls and rights, so a naive convex hull ruins the task; mass = computed volume × sampled density (center-of-mass variation is part of the diversity, not a nuisance).
4. **Validation gauntlet** (Part A audit philosophy, applied to assets): spawn upright → stable 5 s; spawn on side → settles without jitter; graspability check — some rim/body/handle width fits the Franka's ~8 cm opening (record *which* grasp sites pass). Reject or flag failures before the registry.
5. **Asset registry:** each passing cup stored as USD + `params.json`; the episode generator samples cups from the registry exactly like it samples lighting. Target **200–500 cups** — beyond that, geometry diversity saturates and material/lighting randomization matters more.

**Plus a held-out real set:** 10–20 curated Objaverse mugs (license-checked, cleaned, same gauntlet) reserved as an **eval-only** set — "trained on procedural cups, evaluated on real-scan cups" is the generalization chart for Plan 2's E2 and the technical report.

**Task-specific note:** handles split righting into two behaviorally distinct sub-distributions — handleless cups roll freely (the characteristic failure), handled cups rest in stable poses and can be grasped by the handle. Track them separately in metadata; their success rates will differ and customers will ask.

**Task spec:**
- Scene: existing tabletop; cup spawned **lying on its side**, randomized tip direction (360°), roll angle, and position; optional distractors.
- Success: cup upright (vertical-axis alignment within ~10°), base in contact with table, stable for ≥ 60 steps, gripper retreated.
- Scripted expert: read cup pose → side grasp on the body (approach perpendicular to the cup's lying axis) → lift ~10 cm → wrist rotation ~90° to bring base downward → lower until base contact → open gripper → retreat. Tune grasp height along the body so the rotated cup clears the table.
- Failure modes to keep (categorized, per Part A taxonomy): cup rolls away during approach (cylindrical objects roll — this is the task's characteristic difficulty and *valuable* data), slip during rotation, placed-but-toppled.
- Dense labels: per-step cup-axis angle from vertical (a smooth progress signal, same selling point as pouring's fill-fraction).

**Milestones:**
1. Cup registry live: ≥ 200 procedurally generated, gauntlet-validated cups + the held-out Objaverse eval set.
2. Scripted righting from one canonical side-lying pose, ≥ 70% success (single canonical cup).
3. Randomized tip directions/positions *and* registry-sampled cups ≥ 60% success (rolling and geometry variety will cost you some — acceptable).
4. 5–10k episodes generated through the standard pipeline + audits + dataset card (cup params in every episode's metadata).

**Bonus once done:** chain it — righting → grasp → (later) pour from the cup you just righted. Multi-step episodes composed from verified single-task experts are a catalog item almost nobody sells.

---

## Part B — Task 2: Pouring liquid between cups

**Physics approach:** particle-based fluid (PhysX particle system in Isaac / Warp). Honest constraints to design around:
- Particle fluids are expensive: expect 5–20× slower episode generation than rigid grasping. Mitigate with modest particle counts (a few thousand), small liquid volumes, and shorter episodes.
- Visual realism of particle water is mediocre out of the box (blobby). Mitigation: isotropic particle rendering + slightly viscous liquids read better; also generate variants with colored liquids (juice-like) which look more plausible than clear water at low particle counts.
- Sim-to-real fidelity of fluid dynamics is limited — position the data as *behavioral* (tilt trajectories, spill avoidance, timing), which transfers, rather than fluid-accurate.

**Task spec:**
- Scene: two containers (source pre-filled, target empty), Franka grasps source, pours target to a fill threshold, replaces source.
- Success: ≥ X% of particles in target, ≤ Y% on table (X, Y in config; e.g., 80/5).
- Scripted expert: grasp (reuse Part A controller) → transport → tilt profile parameterized by (angle rate, hold duration, height) → return. Randomize fill levels, container shapes/sizes, relative positions.
- Rich labels: per-step particle-in-target count (a *dense progress signal* no real-world dataset can provide cheaply — highlight this on the dataset card; it's a genuine synthetic-data advantage).

**Milestones:**
1. Fluid sandbox: particles pour believably between two fixed cups (no robot).
2. Robot + scripted pour, single configuration, ≥ 60% success.
3. Randomized generation at scale: 5k episodes + audits + card.

---

## Part C — Task 3: Chopping vegetables

**Reality check:** true mesh cutting in real time is an unsolved/expensive simulation problem. **Do not attempt runtime mesh cutting.** Use the standard swap trick, which is how game engines and other robotics sims handle it:

- Each vegetable asset exists in N pre-cut states (whole → 2 pieces → 4 pieces...), authored once in Blender (scripted slicing, batchable).
- At runtime: detect knife-vegetable contact with sufficient downward force at a cut plane → despawn current state, spawn next state with matched pose/velocity. Visually and behaviorally convincing; physically simple.
- Randomize: vegetable type (cucumber, carrot, zucchini — elongated ones first, they slice cleanly), size, cut positions, board pose.

**Task spec:**
- Scene: cutting board, vegetable, knife (start in gripper — knife *grasping* is its own hard task; defer it).
- Success: vegetable reaches ≥ K pieces with all pieces on the board.
- Scripted expert: position over cut plane → press with force profile → lift → shift → repeat.
- Labels: piece count per step, cut positions, force profiles.

**Milestones:**
1. Blender pipeline producing pre-cut asset families (aim: 3 vegetables × 4 states).
2. Swap mechanic working: knife press swaps states believably.
3. Scripted chopping ≥ 60% success single config → randomized 5k episodes + audits + card.

**Sequencing note:** Part C can start before Part B finishes — the Blender asset work is independent of the fluid work and is a good parallel track (or the first clearly-scoped module to hand to your husband: asset pipeline in, believable cutting out).

---

## Catalog framing (ties to Plan 3)

Each dataset ships identically: LeRobot format, dataset card (task spec, coverage histograms, audit report, success taxonomy, generation cost), sample video grid, and version tag. Three tasks with uniform packaging *is* the catalog — that uniformity is what makes it look like a product instead of three experiments.

**Honest effort estimate at your demonstrated pace:** Part A ~1 week, Part A2 ~1.5–2 weeks (of which the cup asset pipeline ~2–3 days — and it pays back across every later task: pouring reuses the same registry for source/target containers), Part B ~2–3 weeks (fluids will fight back), Part C ~2 weeks (mostly asset pipeline). Fluid compute will also raise your GPU bill — budget 2–3× the grasping generation cost per episode.
