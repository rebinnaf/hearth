# hearth/setup — provider-agnostic bring-up

Get any NVIDIA GPU box — Lambda, RunPod, a lab machine, a bigger card, whatever —
from bare metal to a working hearth toolchain, without the Lambda-specific
knowledge that used to live only in one person's head (and on Lambda's NFS).

> These scripts **codify** [`markdowns/reference/environment.md`](../markdowns/reference/environment.md).
> That doc is the narrative (every failure signature and why); this is the runnable
> version. If they ever disagree, the doc is the source of truth — fix the script.

## Which script?

| Situation | Run | Time |
|-----------|-----|------|
| Brand-new box, nothing installed | [`bootstrap.sh`](bootstrap.sh) | ~30–60 min (Isaac download) |
| Persistent volume already has the install, fresh machine | [`restore.sh`](restore.sh) | ~5 min |
| "It launched yesterday, now it's broken" | [`doctor.sh`](doctor.sh) then re-run the matching one above | seconds |

All three are **idempotent** — safe to re-run; they skip whatever is already done.

## The persistent-volume model (the one thing to understand)

hearth splits **durable** state from the **ephemeral** machine. Everything
expensive — the conda envs, the Isaac Lab clone, the pip cache, the render
caches, the datasets — lives under **`HEARTH_ROOT`**, a volume that must survive
the machine being terminated. The machine itself only ever needs its local
userspace re-installed (graphics libs, driver match), which is why `restore.sh`
is fast.

```
$HEARTH_ROOT/                 # a persistent volume you provide
  miniconda3/                 # both conda envs live here
  IsaacLab/                   # the vendored Isaac Lab clone
  .pip-cache/                 # makes rebuilds fast
  instance-state/             # render caches to rsync onto a fresh machine
    cache-ov/  cache-nvidia/  dot-nv/
```

Set it per provider:

```bash
export HEARTH_ROOT=/lambda/nfs/hearth        # Lambda (the historical default)
export HEARTH_ROOT=/workspace/hearth-env     # RunPod (persistent /workspace volume)
export HEARTH_ROOT=$HOME/hearth-env          # a lab box with a durable home dir
```

If unset, the scripts default to `/lambda/nfs/hearth` when it exists, else
`$HOME/hearth-env`. **Every** version pin and path is an overridable env var —
see the top of [`common.sh`](common.sh).

## Quick start on a fresh box

```bash
git clone <this repo> hearth && cd hearth
export HEARTH_ROOT=/mnt/persistent/hearth     # your durable volume
./setup/bootstrap.sh                          # ~30–60 min, mostly Isaac download
source "$HEARTH_ROOT/miniconda3/etc/profile.d/conda.sh" && conda activate hearth
# smoke test:
cd "$HEARTH_ROOT/IsaacLab" && OMNI_KIT_ACCEPT_EULA=YES \
  ./isaaclab.sh -p scripts/tutorials/00_sim/create_empty.py --headless
```

Then the project's own quick start applies: `pip install -e ".[dev]"`,
`make test` (GPU-free), and the sim runs documented in
[`hearth/scripts/README.md`](../hearth/scripts/README.md).

## Provider matrix

| | Lambda A10 | RunPod | Generic Ubuntu + NVIDIA |
|---|---|---|---|
| Base image | bare Ubuntu 22.04 | template-dependent | your choice |
| Driver preinstalled? | varies (detect it!) | usually yes | varies |
| `HEARTH_ROOT` | `/lambda/nfs/hearth` | `/workspace/...` | a durable mount |
| Persist across teardown | attach NFS at launch, same region | persistent volume | your storage |
| Notes | terminate when idle (~\$1.29/h) | cheaper A6000 option | — |

**Bigger GPU?** It works unchanged (the pins are CUDA-12.8 / driver ≥ recent).
It mostly buys headroom and a faster render — the pour pipeline is **render-bound
and does not parallelize** (2 sim workers max; more starve the renderer), so a
larger card is not a linear speedup. If you change the GPU generation and hit a
CUDA-wheel mismatch, override `HEARTH_TORCH` / `HEARTH_TORCH_INDEX`.

**Not Ubuntu / no `apt`?** `bootstrap.sh` prints the exact package list and skips
the system step (`--skip-system`); install the equivalents for your distro, or
use NVIDIA's Isaac Sim container as the base. Only apt is auto-supported because
that's what every hearth image has been.

## For a teammate — or a cold Claude — landing on a new box

The whole point of committing this is that onboarding no longer needs the
original operator. A new contributor (human or agent) should:

1. Read [`../CLAUDE.md`](../CLAUDE.md) → [`../markdowns/status.md`](../markdowns/status.md)
   (where the project is, what's next) → [`../CONTRIBUTING.md`](../CONTRIBUTING.md)
   (the two-env split, conventions, quality gate).
2. Provision a GPU box **on any provider**, attach a persistent volume, set
   `HEARTH_ROOT`, and run `./setup/bootstrap.sh`.
3. Verify with `./setup/doctor.sh`, then follow the active plan under
   [`../markdowns/milestones/`](../markdowns/milestones/).

The Lambda-specific ops (API-key termination, WebRTC livestream, the per-image
driver quirks) stay in [`environment.md`](../markdowns/reference/environment.md);
they're reference, not requirements. Nothing here binds the project to Lambda.
