---
title: Week 1 — requirements & steps
status: done
owner: hearth-team
updated: 2026-07-02
parent: initialization-plan.md
superseded_by: 
---

# Week 1 — Requirements, Specifications & Step-by-Step Guide

> **Summary.** Week-1 execution: scaffold the repo, stand up Isaac Sim, build the custom cup scene, script the grasp, and randomize spawns. Delivered v0.1.

**Objective:** By end of week 1, a Franka Panda arm reliably grasps a cup in your own Isaac Lab scene, running on a cloud RTX GPU, with a recorded video and a version-controlled repo.

**Your setup context:** local machine has a GTX 1080 (no RT cores → cannot run Isaac Sim). All simulation runs on a rented cloud GPU; local machine is used for coding (VS Code Remote-SSH), notes, and viewing streamed output.

> ⚠️ **Version disclaimer:** Isaac Sim / Isaac Lab install commands change between releases. The commands below reflect the pip-based flow as of mid-2026. Before running anything, cross-check with the official Isaac Lab installation docs (isaac-sim.github.io/IsaacLab). Where they conflict, the official docs win.

---

## 1. Requirements

### 1.1 Cloud instance (the sim machine)

| Item | Requirement | Notes |
|------|-------------|-------|
| GPU | RTX 4090 (24 GB) or A10 (24 GB) | RTX-class mandatory (RT cores). 24 GB VRAM is comfortable; 16 GB minimum. |
| Provider | RunPod or Lambda Labs | Easiest setup; ~$0.40–1.00/hr. Spot/community instances are cheaper but can be preempted — fine for dev, avoid for week-4 bulk runs. |
| OS image | Ubuntu 22.04 LTS | Pick a template with NVIDIA driver ≥ 535 preinstalled (most GPU templates have this). |
| Disk | 80 GB persistent volume | Isaac Sim + assets + datasets are heavy. Persistent volume (~$0.07–0.10/GB/mo) so your env survives instance stops. |
| RAM / CPU | ≥ 32 GB RAM, 8+ vCPU | Standard on GPU templates. |
| Ports | SSH (22); WebRTC streaming port per Isaac docs (typically 8211/49100 range) | Needed for GUI livestream in weeks 1–2. RunPod: expose via their port-mapping UI. |

### 1.2 Local machine

- VS Code + **Remote-SSH** extension (primary dev workflow)
- Git + GitHub account, SSH key added
- Chrome/Edge for the Isaac WebRTC livestream client
- Python 3.10+ locally (for LeRobot visualization later; not needed for sim)
- Your GTX 1080 is fine for everything local.

### 1.3 Software stack (installed on the cloud instance)

| Component | Version policy |
|-----------|----------------|
| NVIDIA driver | ≥ 535 (verify with `nvidia-smi`) |
| Miniconda | latest |
| Python (conda env) | exactly what current Isaac Lab docs specify (3.10 or 3.11) |
| Isaac Sim | latest stable, via pip (`isaacsim` extras) |
| Isaac Lab | latest release tag from `isaac-sim/IsaacLab` — **pin the tag**, don't track `main` |
| ffmpeg | for video encoding (`apt install ffmpeg`) |

### 1.4 Accounts & assets

- GitHub private repo created: `homesim`
- (Optional, day 3) Objaverse or Sketchfab account for a free cup/mug mesh; NVIDIA's bundled assets also include mugs — check those first.
- No NVIDIA account is strictly required for pip installs, but create one anyway (asset access, forums).

### 1.5 Budget guardrails

- Target ≤ $15 cloud spend for week 1 (~20–25 instance-hours).
- **Rule: stop the instance every time you step away.** Persistent volume keeps your work.
- Day 1, after install verifies: save an instance template/snapshot → any future breakage becomes a 5-minute restore.

---

## 2. Repository Specification

Create this structure on day 1 (empty files are fine):

```
homesim/
├── README.md               # one-paragraph project description
├── NOTES.md                # running log: decisions, links, learnings
├── WEEK1.md                # end-of-week report (day 5)
├── environment.md          # exact install steps you actually ran, incl. deviations
├── .gitignore              # exclude datasets/, videos/, __pycache__, *.usd caches
├── homesim/
│   ├── __init__.py
│   ├── tasks/
│   │   └── lift_cup/
│   │       ├── __init__.py
│   │       ├── lift_cup_env_cfg.py    # scene + env config (copied & modified from Isaac Lab lift task)
│   │       └── grasp_controller.py    # scripted grasp state machine
│   ├── scripts/
│   │   ├── run_grasp.py               # runs N episodes, logs success
│   │   └── record_video.py            # runs with camera + video export
│   └── utils/
│       └── success.py                 # programmatic success check (reused in week 3 as label)
├── assets/
│   └── cup/                           # cup mesh + converted USD
└── videos/                            # git-ignored; sync down the good ones
```

**Conventions from day 1** (they pay off in weeks 3–4):

- Every script accepts `--headless` and `--num_envs` flags.
- All tunables (grasp offsets, thresholds, cup spawn region) live in config dataclasses, not inline constants.
- Commit at least once per day; tag `v0.1-week1` on day 5.

---

## 3. Success Specification (what "done" means)

Functional requirements for week 1:

- **F1:** Custom Isaac Lab environment loads: Franka Panda + table + cup; physics stable (cup rests without jitter for 10 s).
- **F2:** Scripted grasp state machine: home → pre-grasp → descend → close → lift ≥ 10 cm → hold 2 s.
- **F3:** Programmatic success function: `success = cup_z > table_z + 0.08 AND gripper_closed for ≥ 60 steps`.
- **F4:** Cup spawn position randomized within a 30×30 cm tabletop region; ≥ 50% grasp success over 20 episodes.
- **F5:** Video (MP4, ≥ 720p) of 3–4 successful grasps.
- **F6:** All of the above reproducible via documented commands in `../../initialization/environment.md`.

Non-goals this week (explicitly out of scope): perception, pouring, cloth, photorealistic kitchen, LeRobot export, parallel envs.

---

## 4. Step-by-Step

### Day 0 — Cloud & repo setup (~2–3 hrs, mostly local)

1. Create RunPod/Lambda account; add payment method; set a billing alert if available.
2. Launch instance: RTX 4090 or A10 template, Ubuntu 22.04, 80 GB persistent volume attached. Note the SSH connection string.
3. `nvidia-smi` on the instance → confirm driver ≥ 535 and the GPU you paid for.
4. Local: install VS Code Remote-SSH, connect to the instance, confirm you can edit files.
5. Create the GitHub repo with the structure in §2; clone it on the instance (add the instance's SSH key to GitHub as a deploy key, or use HTTPS + token).
6. `sudo apt update && sudo apt install -y ffmpeg git tmux` (tmux: long installs survive SSH drops).
7. **Stop the instance.** Log time & cost in NOTES.md (build the habit on day 0).

### Day 1 — Install & verify Isaac (~4–6 hrs)

Work inside `tmux`.

1. Install Miniconda; create env with the Python version the Isaac Lab docs specify:
   ```bash
   conda create -n homesim python=3.10 -y && conda activate homesim
   ```
2. Install Isaac Sim via pip **following the official Isaac Lab "pip installation" page verbatim** (typically):
   ```bash
   pip install --upgrade pip
   pip install 'isaacsim[all,extscache]' --extra-index-url https://pypi.nvidia.com
   ```
3. First-run verification (downloads/caches extensions; slow the first time):
   ```bash
   isaacsim --help   # or the doc's minimal python snippet spawning an empty stage headless
   ```
4. Install Isaac Lab:
   ```bash
   git clone https://github.com/isaac-sim/IsaacLab.git && cd IsaacLab
   git checkout <latest-release-tag>        # pin it; record tag in environment.md
   ./isaaclab.sh --install
   ```
5. Verify with a shipped example, headless + video:
   ```bash
   ./isaaclab.sh -p scripts/environments/zero_agent.py --task Isaac-Lift-Cube-Franka-v0 --headless --video
   ```
   (Exact script paths vary by release — find the lift-cube task in their examples; any Franka task producing an MP4 counts.)
6. **Success criterion:** an MP4 of a Franka doing anything, synced to your local machine (`scp` or VS Code download).
7. Optional but recommended: launch once in livestream mode and connect from your browser via the WebRTC client to confirm GUI access works — you'll want it on days 3–4.
8. Record every command + deviation in `../../initialization/environment.md`. Snapshot the instance. Commit. Stop instance.

**Stuck >2 hrs on one error →** search Isaac Lab GitHub issues; it's almost always driver/Python/version mismatch.

### Day 2 — Study day (~5–6 hrs, local, instance OFF — costs nothing)

Time-boxed; take notes into `../../initialization/notes.md`:

1. **USD basics — 1.5 hr:** prims, stages, references, layers. Source: NVIDIA "USD fundamentals" / Isaac Sim USD intro docs. Goal: reading fluency.
2. **Isaac Lab architecture — 2 hr:** read docs on InteractiveScene, ManagerBased vs Direct environments, and the **event manager (randomization)**. Skim a manipulation task's source end-to-end (the lift-cube one you ran) — you'll copy it tomorrow.
3. **Manipulation minimum — 1.5 hr:** FK vs IK, end-effector pose, grasp pose, what a differential IK controller does. Watch/read any concise explainer. You will *call* Isaac Lab's `DifferentialIKController`, not implement one.
4. **LeRobot format — 30 min:** skim the HuggingFace LeRobot dataset docs (episode structure, features dict). Only to keep week-1 data decisions compatible with week 3.

### Day 3 — Your scene (~5–6 hrs)

1. Copy the lift-cube task package into `homesim/tasks/lift_cup/`; rename; register it under your own task ID (follow how Isaac Lab registers gym tasks). **Never modify library code.**
2. Cup asset:
   - First check NVIDIA's bundled props for a mug (fastest path).
   - Else download a mug mesh (Objaverse), convert to USD via Isaac Sim's importer, add a collision mesh — use **convex decomposition** (a cup is concave; a single convex hull will make the handle/opening ungraspable and physics unstable).
   - Sanity-check mass (~0.2–0.4 kg) and scale (real cup ≈ 8–10 cm tall).
3. Replace the cube prim in your env config with the cup USD; set spawn pose on the table.
4. Minimal set dressing: table prim with any wood texture, ground plane, one dome/sphere light.
5. Run with livestream GUI; **success criterion:** cup rests stably ≥ 10 s (no jitter/vibration/explosion). If unstable → fix collision mesh first, then solver iteration counts.
6. Commit + screenshot in repo. Stop instance.

### Day 4 — Scripted grasp (~6–8 hrs, the hard day)

1. In `grasp_controller.py`, implement a state machine driving the arm via `DifferentialIKController` (or the copied task's IK action term):
   - States: `HOME → PRE_GRASP (10 cm above cup) → DESCEND → CLOSE_GRIPPER → LIFT (+10 cm) → HOLD (2 s)`
   - Transitions on EE-pose error < threshold or step timeouts.
2. Read the cup pose directly from sim state (privileged info — correct for scripted data generation; no cameras/perception this week).
3. Grasp pose for a cup: side grasp on the rim/body usually beats top-down on the opening; expect to tune approach offset and gripper width. Log every attempt's parameters.
4. Implement `utils/success.py` per spec F3.
5. Iterate until **5 consecutive successes from a fixed cup position.**
6. Commit. Stop instance.

**Common failure modes:** gripper closes early (transition thresholds too loose); cup slides (increase friction material on cup+fingers); IK oscillation (reduce commanded step size).

### Day 5 — Variation + recording + report (~4–5 hrs)

1. Randomize cup spawn within a 30×30 cm region using Isaac Lab's **event manager** (reset-mode event). Do not hand-roll randomization — week 2 builds on this manager.
2. `run_grasp.py --episodes 20` → log success rate. **≥ 50% passes**; ≥ 70% is a bonus, don't over-tune.
3. `record_video.py` → capture 3–4 clean successes from a pleasant camera angle; encode MP4; sync locally.
4. Write `week-1-report.md`: what works, success rate, tuning notes, known issues, week-2 entry points.
5. Tag:
   ```bash
   git tag v0.1-week1 && git push --tags
   ```
6. Snapshot instance. Stop instance. Log total week-1 cloud spend in NOTES.md.

---

## 5. Troubleshooting Quick Table

| Symptom | Likely cause | Fix |
|---|---|---|
| Isaac Sim won't start / crashes on launch | driver < 535, wrong Python, mixed install sources | Recheck `nvidia-smi`; rebuild conda env; follow official docs only |
| Black/empty render in stream | livestream port not exposed | Map the WebRTC ports in provider UI; verify with docs' streaming guide |
| Cup jitters or explodes | bad collision mesh / too-large timestep | Convex decomposition collider; default physics dt; more solver iterations |
| Grasp always slips | low friction, wrong gripper width | Physics material with friction ≥ 1.0 on fingers+cup; tune close width |
| IK arm oscillates | command step too aggressive | Smaller pose deltas per step; damp the controller |
| Everything is slow | rendering during logic runs | Use `--headless` whenever you don't need visuals |
| SSH dropped mid-install | no tmux | Always work inside `tmux` |

---

## 6. End-of-Week Checklist

- [ ] F1–F6 in §3 all satisfied
- [ ] `../../initialization/environment.md` reproduces the setup from a fresh instance
- [ ] Instance snapshot saved; total spend logged (target ≤ $15)
- [ ] Repo tagged `v0.1-week1`; NOTES.md + WEEK1.md written
- [ ] Video synced locally — this clip is the first thing you'll show your PhD friend

**Next:** Week 2 (domain randomization) starts from the event-manager hook you created on day 5 — one config object controlling cup, textures, lighting, cameras, physics.
