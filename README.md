# hearth

**Photorealistic synthetic training data for household robot manipulation**, built
on NVIDIA Isaac Sim 5.1 + Isaac Lab v2.3.2.

A Franka Panda arm grasps, rights, and pours cups on a domain-randomized kitchen
tabletop. Every episode is rendered with RTX path tracing, exported in
**LeRobot v3** format, with the full randomization record saved per episode.

---

## Start here

| You want to… | Go to |
|--------------|-------|
| Understand where the project is right now | [`markdowns/status.md`](markdowns/status.md) |
| See the whole doc map | [`markdowns/README.md`](markdowns/README.md) |
| Set up and contribute | [`CONTRIBUTING.md`](CONTRIBUTING.md) |
| Stand up a GPU box (any provider) | [`setup/README.md`](setup/README.md) — `./setup/bootstrap.sh` |
| Lambda-specific ops / driver quirks | [`markdowns/reference/environment.md`](markdowns/reference/environment.md) |

## Repository layout

```
hearth/            Python package (the pipeline)
  assets_gen/        procedural cup registry generation
  tasks/             lift_cup / right_cup / pour_cup — each a self-contained task
                     (env|scene · controller · success · run) — see tasks/README.md
  data/              recorder, LeRobot converter, audits, offline outcome classifier
  scripts/           cross-task tooling by domain — see scripts/README.md
  paths.py           deployment paths — loads config/paths.toml (see Configuration)
config/            config/paths.toml — where data / repo / conda live (see Configuration)
markdowns/         all docs (status, sprint, dataset-generation, reference)
viewer/            dataset viewer — Vite + React + Chakra UI (pnpm)
tests/             GPU-free pytest suite
assets/cup/        the reference cup USD (tracked); media/ videos/ are git-ignored
.nfs-mirror/       local mirror of synced server data — datasets + cup registry (git-ignored)
vendor/IsaacLab    read-only clone for source reading (git-ignored)
```

## The two environments

There is **no GPU on the dev Mac** — coding, docs, git, and the viewer happen
locally; all simulation runs on a cloud A10. Two conda envs are used on the box
because their pins conflict:

- **`hearth`** — Isaac Sim 5.1 + Isaac Lab v2.3.2. All sim / rendering.
- **`lerobot`** — numpy 2 + lerobot 0.4.4. Dataset conversion.

Restore instructions: [`markdowns/reference/environment.md`](markdowns/reference/environment.md).

## Configuration

Every machine-specific filesystem path lives in **one file**,
[`config/paths.toml`](config/paths.toml) — the data/assets root, plus where the
code checkout and conda install sit on the sim box. Everything else is *derived*
from `nfs_root`, so moving hearth to another server is a one-line edit:

```toml
# config/paths.toml
nfs_root = "/lambda/nfs/hearth"   # assets/, gen/, … all hang off this
```

`hearth/paths.py` loads it (stdlib `tomllib`, no extra deps) and exposes the
derived paths. Import from there instead of hardcoding:

```python
from hearth import paths
cups = paths.CUPS        # <nfs_root>/assets/cups ; also HDRIS, PBR, PROPS, REPO, …
```

For a one-off without editing the file, set `HEARTH_NFS_ROOT` (or `HEARTH_REPO`).
Locally, that's how you point the Mac-runnable scripts at the synced mirror:

```bash
export HEARTH_NFS_ROOT="$PWD/.nfs-mirror"
```

`.nfs-mirror/` is a git-ignored local copy of the server's data (datasets +
procedural cup registry); the source of truth is the NFS filesystem on the sim box.

## Quick start (local, GPU-free)

```bash
# Python: tooling + tests
pip install -e ".[dev]"
make lint        # ruff check .
make test        # pytest tests/

# Viewer: modern SPA over the pre-built dataset clips
make viewer-install   # cd viewer && pnpm install
make viewer-dev       # http://localhost:3000
```

Run `make help` for every task. Sim runs are documented in
[`hearth/scripts/README.md`](hearth/scripts/README.md) and
[`CONTRIBUTING.md`](CONTRIBUTING.md).

## Datasets shipped so far

Cards in [`markdowns/milestones/dataset-generation/`](markdowns/milestones/dataset-generation/): `hearth-lift-cup`,
`hearth-right-cup-5k`, `hearth-pour-cup-v03`. Each carries a per-episode
randomization record and an independent audit report.
