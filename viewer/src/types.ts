export type Audit = {
  generated?: string;
  rejection_rate: number;
  warn: number;
  label_flags: number;
  checks_run?: string[];
};

export type DatasetEntry = {
  id: string;
  source_dir: string;
  episodes: number;
  frames: number;
  fps: number;
  cams: string[];
  labeled: boolean;
  failures: number;
  has_params: boolean;
  hdris?: number | null;
  audit?: Audit | null;
};

export type Episode = {
  episode_index: number;
  length_s: number;
  cams: string[];
  success: boolean;
  failure_mode: string;
  outcome?: string;
  audit?: { verdict: string; flags: string[] };
  params: Record<string, unknown>;
};

export type Manifest = {
  name: string;
  fps: number;
  total_episodes: number;
  total_frames: number;
  cams: string[];
  episodes: Episode[];
};

export const DATASET_TITLES: Record<string, string> = {
  "lift-cup-demo-v2": "hearth · lift-cup demo v2 — kitchen scenes",
  "lift-cup-100ep": "hearth · lift-cup v1 (pre-realism)",
  "lift-cup-mixed60": "hearth · lift-cup mixed-60 (strategy axes)",
  "right-cup-5k": "hearth · right-cup 5k",
  "pour-cup-v03": "hearth · pour-cup v03 (handled + handleless)",
  "cmu-franka-exploration": "external · CMU Franka exploration (real robot)",
};
