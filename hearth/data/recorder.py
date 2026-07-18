"""Per-episode intermediate recording for the two-stage data pipeline (week 3).

Stage 1 (this module, runs in the sim process / `hearth` env): buffer each
env's frames in RAM and flush one .npz per finished episode plus a JSONL
manifest line. No lerobot import — the sim env and the dataset-writer env are
irreconcilable (see environment.md "lerobot install").

Stage 2 (`hearth/data/convert_to_lerobot.py`, runs in the `lerobot` env):
reads this layout and writes the LeRobotDataset v3 + params.parquet sidecar.

Intermediate layout:
    <out_dir>/meta.json                    run-level schema (fps, cams, dims)
    <out_dir>/episodes.jsonl               one line per episode: file, length,
                                           success, params, stale-frame stats
    <out_dir>/episodes/episode_000000.npz  rgb_<cam> (T,H,W,3) u8,
                                           [depth_<cam> (T,H,W) f16,]
                                           state (T,16) f32, action (T,8) f32,
                                           [extras: e.g. cup_pos (T,3), cup_quat (T,4)]

Extras are privileged per-step signals (cup pose, controller state) for the
outcome classifier and the intermediates audit. Like depth, they live in the
npz only — the converter never ships them.

Alignment contract (the classic off-by-one lives or dies here): a frame is
(obs_t, action_t) where action_t was computed FROM obs_t and is applied at the
NEXT sim step. The caller must capture obs and action at the same point in the
loop, after done-envs have been flushed — the post-reset observation belongs
to the next episode.
"""

import json
import time
from pathlib import Path

import numpy as np

SCHEMA_VERSION = 1


class EpisodeRecorder:
    """Buffers per-env steps; flushes one npz per episode. Vectorized-env aware."""

    def __init__(
        self,
        out_dir: str | Path,
        num_envs: int,
        fps: int,
        task: str,
        camera_names: list[str],
        record_depth: bool = False,
    ):
        self.out_dir = Path(out_dir)
        self.episodes_dir = self.out_dir / "episodes"
        self.episodes_dir.mkdir(parents=True, exist_ok=True)
        self.num_envs = num_envs
        self.fps = fps
        self.task = task
        self.camera_names = list(camera_names)
        self.record_depth = record_depth
        self.episode_count = 0
        # per-env buffers: lists of per-step arrays
        self._buf: list[dict[str, list]] = [self._empty_buffer() for _ in range(num_envs)]
        self._manifest = open(self.out_dir / "episodes.jsonl", "w")
        self._meta_written = False
        self._t_start = time.monotonic()

    def _empty_buffer(self) -> dict[str, list]:
        buf: dict[str, list] = {"state": [], "action": []}
        for cam in self.camera_names:
            buf[f"rgb_{cam}"] = []
            if self.record_depth:
                buf[f"depth_{cam}"] = []
        return buf

    def add_frames(
        self,
        rgb: dict[str, np.ndarray],  # cam -> (N, H, W, 3) uint8
        state: np.ndarray,  # (N, state_dim) float32
        action: np.ndarray,  # (N, action_dim) float32
        depth: dict[str, np.ndarray] | None = None,  # cam -> (N, H, W) float
        extras: dict[str, np.ndarray] | None = None,  # name -> (N, ...) privileged per-step signals
    ):
        """Append the current step for every env. Arrays are copied (sim reuses buffers)."""
        for i in range(self.num_envs):
            buf = self._buf[i]
            buf["state"].append(state[i].copy())
            buf["action"].append(action[i].copy())
            for cam in self.camera_names:
                buf[f"rgb_{cam}"].append(rgb[cam][i].copy())
                if self.record_depth:
                    buf[f"depth_{cam}"].append(depth[cam][i].astype(np.float16))
            if extras:
                for k, v in extras.items():
                    buf.setdefault(k, []).append(v[i].copy())
        if not self._meta_written:
            self._write_meta(rgb, state, action, sorted(extras) if extras else [])

    def buffers(self, env_id: int) -> dict[str, np.ndarray]:
        """Stacked arrays of the in-flight episode for env_id — lets the caller
        classify the outcome (hearth.data.outcome) before flush(). Empty dict
        if nothing is buffered."""
        buf = self._buf[env_id]
        if not buf["action"]:
            return {}
        return {k: np.stack(v) for k, v in buf.items() if v}

    def flush(self, env_id: int, success: bool, params: dict) -> int | None:
        """Episode in `env_id` just ended: write it out and clear the buffer.

        Returns the episode index, or None if the buffer was empty (e.g. an env
        that resets on the very first post-reset() step).
        """
        buf = self._buf[env_id]
        length = len(buf["action"])
        if length == 0:
            return None
        ep_idx = self.episode_count
        arrays = {k: np.stack(v) for k, v in buf.items()}
        path = self.episodes_dir / f"episode_{ep_idx:06d}.npz"
        np.savez(path, **arrays)  # uncompressed: rendered RGB gains little from zlib

        record = {
            "episode_index": ep_idx,
            "file": f"episodes/{path.name}",
            "length": length,
            "success": bool(success),
            "task": self.task,
            "stale_frame_frac": {
                cam: self._stale_fraction(arrays[f"rgb_{cam}"]) for cam in self.camera_names
            },
            "params": params,
        }
        self._manifest.write(json.dumps(record) + "\n")
        self._manifest.flush()

        for cam, frac in record["stale_frame_frac"].items():
            if frac > 0.8:
                print(
                    f"WARNING: episode {ep_idx} {cam}: {frac:.0%} of consecutive frames "
                    "identical — camera may not refresh every control step",
                    flush=True,
                )
        self._buf[env_id] = self._empty_buffer()
        self.episode_count += 1
        return ep_idx

    @staticmethod
    def _stale_fraction(frames: np.ndarray) -> float:
        """Fraction of consecutive frame pairs that are bit-identical."""
        if len(frames) < 2:
            return 0.0
        same = [np.array_equal(frames[t], frames[t - 1]) for t in range(1, len(frames))]
        return round(float(np.mean(same)), 4)

    def _write_meta(self, rgb: dict, state: np.ndarray, action: np.ndarray, extras: list[str]):
        cam0 = rgb[self.camera_names[0]]
        meta = {
            "schema_version": SCHEMA_VERSION,
            "fps": self.fps,
            "task": self.task,
            "cameras": self.camera_names,
            "image_hw": [int(cam0.shape[1]), int(cam0.shape[2])],
            "state_dim": int(state.shape[1]),
            "action_dim": int(action.shape[1]),
            "record_depth": self.record_depth,
            "extras": extras,
        }
        (self.out_dir / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
        self._meta_written = True

    def close(self):
        """Discard in-flight partial episodes (never flushed) and finish the manifest."""
        pending = sum(1 for b in self._buf if len(b["action"]) > 0)
        self._manifest.close()
        elapsed_h = (time.monotonic() - self._t_start) / 3600
        rate = self.episode_count / elapsed_h if elapsed_h > 0 else 0.0
        print(
            f"RECORDER: {self.episode_count} episodes written, {pending} partial discarded, "
            f"{rate:.0f} eps/hr wall-clock",
            flush=True,
        )
