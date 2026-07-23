# hearth viewer

Dataset browser for the hearth episodes — **Vite + React + TypeScript + Chakra UI**,
charts with **Recharts**, package manager **pnpm**.

```bash
pnpm install
pnpm dev            # http://localhost:3000
pnpm build          # type-check + production build to dist/
pnpm lint           # eslint
pnpm format         # prettier --write
```

## What it shows

- **Overview** (`/`) — hero, headline stats, and the table of browsable datasets
  (read from `public/data/index.json`).
- **Browse** (`/browse?ds=<id>`) — thumbnail grid with filters (outcome, failure
  mode, table texture, cup scale); click an episode for the dual-camera clips and
  the full per-episode parameter table.
- **Stats** (`/stats?d=<id>`) — distributions computed live from each set's
  randomization record (spawn scatter, category bars, histograms).

## Data contract (do not break silently)

The app reads pre-built data from `public/data/` (git-ignored, regenerable):

```
public/data/
  index.json                 # { datasets: DatasetEntry[] }
  <id>/episodes.json         # { name, fps, cams, episodes: Episode[] }
  <id>/clips/ep<NNNNN>_<cam>.mp4
  <id>/thumbs/ep<NNNNN>.jpg
```

That structure is produced by
`hearth/scripts/datasets/build_viewer_data.py` (run in the `hearth-lerobot` venv).
The shared TypeScript shapes live in `src/types.ts` — keep them in step with the
builder's output.

## Structure

```
src/
  main.tsx            ChakraProvider + Router
  App.tsx             routes
  theme.ts            fixed dark palette + chart colors
  types.ts            data-contract types
  components/         Layout (nav), StatTiles
  pages/              Home, Browse, Stats
  charts/             CategoryBars, Histogram, SpawnScatter (Recharts)
```

Deployment note: this is an SPA using `BrowserRouter`. Static hosts must rewrite
unknown routes to `index.html` (Vercel/Netlify do by default).
