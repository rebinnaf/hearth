"""Week-3 Day-1 API spike: prove the lerobot write -> load -> decode cycle
on synthetic data before any sim code touches it.

Creates a tiny 2-episode dataset (dummy images/state/action) through the
LeRobotDataset v3 creation API, then loads it back and checks shapes.

Runs in the `lerobot` conda env (two-stage design — the sim env never
imports lerobot; see environment.md "lerobot install").

Findings baked in (2026-07-14):
- `dataset.finalize()` is mandatory before the dataset is readable: episode
  metadata is buffered (metadata_buffer_size=10) and parquet writers stay
  open until then. Without it, an in-process load-back falls through to a
  HuggingFace Hub fetch and dies with a 401.
- `save_episode()` accepts no custom columns -> per-episode PARAMS +
  success go in a `params.parquet` sidecar keyed by `episode_index`.
"""

import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from lerobot.datasets.lerobot_dataset import LeRobotDataset

OUT = Path("/tmp/spike_dataset")
FPS = 50
NUM_ENVS_STEPS = 20  # steps per fake episode


def main():
    if OUT.exists():
        shutil.rmtree(OUT)

    features = {
        "observation.images.cam_front": {
            "dtype": "video",
            "shape": (64, 64, 3),
            "names": ["height", "width", "channel"],
        },
        "observation.state": {
            "dtype": "float32",
            "shape": (16,),
            "names": [f"s{i}" for i in range(16)],
        },
        "action": {
            "dtype": "float32",
            "shape": (8,),
            "names": [f"a{i}" for i in range(8)],
        },
    }

    dataset = LeRobotDataset.create(
        repo_id="hearth/spike",
        fps=FPS,
        root=OUT,
        features=features,
        robot_type="franka",
    )

    params_rows = []
    for ep in range(2):
        for step in range(NUM_ENVS_STEPS):
            frame = {
                "observation.images.cam_front": (
                    np.random.randint(0, 255, (64, 64, 3), dtype=np.uint8)
                ),
                "observation.state": np.random.randn(16).astype(np.float32),
                "action": np.random.randn(8).astype(np.float32),
                "task": "pick up the cup and lift it",
            }
            dataset.add_frame(frame)
        dataset.save_episode()
        # stand-in for the real PARAMS dict from run_grasp.py
        params_rows.append(
            {
                "episode_index": ep,
                "success": ep % 2 == 0,
                "params_json": json.dumps({"cup_yaw": 0.5 * ep, "cup_scale": 0.7 + 0.1 * ep}),
            }
        )

    dataset.finalize()  # flush parquet writers + buffered episode metadata

    pd.DataFrame(params_rows).to_parquet(OUT / "params.parquet", index=False)

    print(f"SPIKE_WRITE_OK: {OUT}", flush=True)

    # load back, exactly as a training script would
    loaded = LeRobotDataset(repo_id="hearth/spike", root=OUT)
    print(f"num_episodes={loaded.num_episodes} num_frames={loaded.num_frames}", flush=True)

    sample = loaded[0]
    for k in ("observation.images.cam_front", "observation.state", "action"):
        v = sample[k]
        shape = tuple(v.shape) if isinstance(v, torch.Tensor) else np.shape(v)
        dtype = v.dtype if isinstance(v, torch.Tensor) else type(v)
        print(f"{k}: shape={shape} dtype={dtype}", flush=True)

    # sidecar round-trip: params must be joinable on episode_index
    params = pd.read_parquet(OUT / "params.parquet")
    assert len(params) == loaded.num_episodes, "one params row per episode"
    row = params.set_index("episode_index").loc[1]
    recovered = json.loads(row["params_json"])
    assert recovered["cup_scale"] == 0.7 + 0.1 * 1, recovered
    assert not row["success"]
    print(f"SPIKE_PARAMS_OK: {recovered}", flush=True)

    print("SPIKE_LOAD_OK", flush=True)


if __name__ == "__main__":
    main()
