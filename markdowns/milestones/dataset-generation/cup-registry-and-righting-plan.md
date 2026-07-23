---
title: Plan a2 — cup registry & righting task
status: done
owner: hearth-team
updated: 2026-07-19
parent: dataset-generation-plan.md
superseded_by: 
---

# Plan-1 Part A2 — requirements and steps (cup righting + procedural cup registry)

> **Summary.** A per-task plan under plan-1: generate a 300-cup procedural registry and a right-the-cup manipulation task, then ship a righting dataset.

Working doc, same convention as `../../dataset-generation/quality-and-audits.md`. Overnight autonomous session 2026-07-18: Mac pipeline + instance validation ran interleaved with the plan-1A step-9 gates.

**Deviation from plan-1 wording:** mesh generation = **trimesh + manifold3d + CoACD + usd-core**, not headless Blender (not installed; these have Intel-Mac wheels; pipeline is unit-testable; identical USD output). `coacd` pinned **==1.0.7** — newer wheels are Apple-Silicon-only. New venv `~/.venvs/hearth-assets`.

## Architecture

- `hearth/assets_gen/` (torch-free): `params.py` (CupParams — "the params ARE the cup"; plan-1 ranges; handleless cups cap top radius at 3.74 cm so the rim stays graspable), `profile.py` (closed (r,z) material loop → revolved solid whose volume = material volume), `meshgen.py` (revolve + clipped-torus handle union via manifold; CoACD wrapper tuned t=0.12 + light MCTS ≈ 10 s/cup; `decompose_adaptive` retries finer when hulls over-inflate — concave/hourglass profiles), `usd_author.py` (usd-core authoring: `/Cup` Xform RigidBody+Mass+COM, `/Cup/Visual`, `/Cup/Collisions/piece_XX` convexHull colliders — **no Kit needed**), `gauntlet.py` (static checks G1–G7), `registry.py` (registry.json index; `passing_usd_paths()` feeds MultiUsdFileCfg; `coverage_stats()` for the card).
- Per-cup size/mass **baked into each USD**; **no runtime scale/mass events** on registry cups (the known 100× MultiUsd-scale bug).
- Task: `hearth/tasks/right_cup/` — env cfg subclasses lift task (side-lying spawn, roll+yaw randomization, MultiUsd registry with canonical-cup fallback), `righting_controller.py` (HOME→PRE_GRASP→DESCEND→CLOSE→LIFT→ROTATE→LOWER→RELEASE→RETREAT; wrist rotation about w = u×ẑ so R(90°,w)·u = ẑ — math proven in `tests/test_righting_math.py`), `hearth/utils/righting_success.py` (tilt <10°, base down, 60-step latch, gripper retreated), `hearth/scripts/run_right.py` (extras + cup_id resolution from MultiUsd composition arcs).
- Fallback if Mac-authored physics misbehaves: `hearth/scripts/fix_cup_physics.py` (Kit re-authoring). Dynamic validation: `hearth/scripts/gauntlet_sim.py` (upright 5 s stable / side settle) fills `gauntlet.sim` in registry.json.

## Static gauntlet catalog (Mac, at generation)

| id | check |
|---|---|
| G1 | watertight, winding-consistent, single body, <50k faces |
| G2 | mesh volume within ±25 % of analytic shell; mass ∈ [0.02, 0.8] kg |
| G3 | 2–32 hulls; **cavity-open probe**; hull/mesh volume ≤1.9; **bottom-flat probe** (≥70 % base coverage — the historical 35° handle-lean bug) |
| G4 | grasp sites vs Franka 8 cm: rim/body width ≤7.5 cm, handle entry ≥2 cm; reject if NO site fits; record which fit |
| G5 | tipping angle ≥20°, COM inside base |
| G6 | all params inside sampling ranges |
| G7 | USD round-trip: schemas, mass value, piece count, bbox height, Z-up/meters |

Sim-dynamic (instance): upright drift <5 mm & tilt <5° after 5 s; side-spawn rest velocity <0.02 after 3 s.

## Status checkboxes

- [x] **MILESTONE 4 — `hearth-right-cup-5k` SHIPPED (2026-07-19).** 4,892 episodes / 2.9 M frames, 57.6 % success, 8 kitchens, full righting-outcome taxonomy (99.8 % coverage), handled 41 % vs handleless 80 %, three-way verification (stage-1 audits per batch → 2.0 % rejection at conversion → stage-2 audit 4,892/4,892 clean → full packet scan exact). Card: `dataset-right-cup.md`. Known limitation: 59 distinct cups (MultiUsd binds per env at startup — per-run axis like HDRI). ~22 h wall, ≈ $29 incl. two recovered incidents (Kit shutdown-hang zombie; interrupted-conversion redo — both now guarded in the driver).

- [x] **A2-1 venv** — trimesh 4.12.2, manifold3d, coacd 1.0.7, usd-core 26.5 (+shapely/networkx/rtree for slice/boolean paths).
- [x] **A2-2 tracer bullet** — hardcoded cup end-to-end: watertight, volume/analytic = 1.01, cavity open through 18 hulls, USD reopens with correct schemas.
- [x] **A2-3 core modules + tests** — `tests/test_cupgen.py` (200-param profile sweep, 20 built cups, cavity probe) passes in ~14 s.
- [x] **A2-4 USD authoring** — tracer-verified; PhysX-attr risk documented, fallback written.
- [x] **A2-5 static gauntlet** — pilot found two real issues, both fixed: concave profiles need `decompose_adaptive` (hull bloat 1.9–2.25 at default settings), handleless cups need the rim-width sampling cap (pass rate 45 % → 100 % on re-pilot).
- [~] **A2-6 registry batch** — 300-cup run IN PROGRESS (95 % pass rate at last check).
- [x] **A2-7 preview** — `preview_cups.py` → rerun Mesh3D grid + hidden collision-hull layer (pilot .rrd verified; full registry preview generated at wrap-up → `media/cups-preview.rrd`).
- [x] **A2-8 scaffolding** — all files written + py_compiled; quaternion math numpy-proven.
- [x] **A2 instance gates** — DONE 2026-07-18 overnight:
  - Schema validation: Mac-authored physics **perfect under PhysX** (0.0 drift/tilt upright) — no Kit fallback needed.
  - `gauntlet_sim` full registry: **300/300 pass** (216 settle on side, 84 keep rolling — realistic; only explosive physics rejects). One-slice-per-process driver (`simulation_app.close()` hangs headless — py-spy diagnosed; `os._exit` + timeout wrappers).
  - Righting, registry cups fixed pose: **14/20 (70 %)** — milestone-2 bar met. Randomized tips + positions: 45 % → 50 % (grasp-yaw folding into the reachable half-plane) → **18/20 (90 %)** at 12 s episodes (10 s starved the 60-step latch; 15/20 were ending upright but not latching) — **milestone-3 bar (60 %) exceeded**.
  - Two-phase rotation design: rotate to 78° up high (wrist-friendly), LOWER, SQUARE the last 12° at the bottom with a dipped position target, release, retreat.
  - **Canonical-cup gates are void**: the repo's `assets/cup/cup.usd` still references the YCB domed-bottom mug (35° handle-lean — it physically cannot stand within 10°). The week-2 SM_Mug_A2 rebuild never landed in this file; a naive rebuild hits the raw-asset 100× unit-scale trap. Backup at `cup.usd.ycb-backup` on the instance; registry cups are the go-forward path. **Flag for user: the lift task has been settling a leaning mug since day 3.**
  - 8-ep righting record smoke: 7/8, `cup_id` resolved for all episodes under MultiUsd, intermediates audit 8/8 clean (grasp-taxonomy checks now task-gated).
- [x] **A2-10 Objaverse eval set** — 15 CC-BY mugs (licenses + authors recorded) in `assets/cups_eval`, 4.2 MB of USDs, GLB cache cleared.

## Instance-session results so far (2026-07-18 overnight, merged with plan-1A step 9)

- Extras smoke: 8/8 episodes ok; outcomes classified in-sim; alignment witnesses ran on all episodes.
- **Top-down regression gate: 20/20 (100 %)** — strategy machinery didn't disturb the default path.
- **Side-grasp gate: 17/20 (85 %)** after two fixes (angled 40° approach from the front hemisphere; grasp z 0.045→0.010 — SM_Mug_A2's root is its CENTER, frame-strip debug caught fingers closing above the rim). Residual PRE_GRASP timeouts (~11/20 episodes) recover via timeout-advance; azimuth-range tuning is a polish item.
- **5k-set audit: 139/5000 (2.78 %) label flags** — the audit independently rediscovered the documented ~2.8 % early-release success-then-drop caveat. Headline number for the writeup.
- Fabric PBR fetch: 14/15 sets on NFS.
- 60-ep mixed pipeline run (all features + audits + `--audit require` conversion): launched, results pending.

## Open risks / notes

- PhysX attrs on usd-core-authored colliders — resolved by the one-cup instance check (pending); fallback ready.
- `events.cup_scale = None` removal semantics under configclass — verified on instance when the registry gate runs.
- MultiUsd cup-id readback via `GetPrimStack` reference walk — validated in the righting record smoke.
- Righting outcome taxonomy (righted / rolled_away / slip_during_rotation / placed_but_toppled) deferred — grasp classifier reports `unknown` on righting episodes for now; extend `outcome.py` before generating the 5–10k righting set.
