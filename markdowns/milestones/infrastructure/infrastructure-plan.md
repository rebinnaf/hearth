---
title: Plan 3 — infrastructure
status: draft
owner: hearth-team
updated: 2026-07-18
parent: 
superseded_by: 
---

# Plan 3 — Infrastructure: Store, Version, and Serve the Datasets

> **Summary.** Phase-2 plan: the infrastructure to run generation reliably at scale — orchestration, storage, and cost controls.

**Goal:** turn datasets from "files on a cloud disk" into a durable, versioned, browsable catalog that one command can publish and one link can deliver.

**Guiding rule: aggressively boring.** No Kubernetes, no data lakehouse, no microservices. Every component below is chosen so 1–2 part-time people can operate it. The infra's job is to *not be interesting* until customers force it to be. This plan is also the cleanest module to hand to your husband end-to-end (infra + CV background, fully decoupled from Isaac work via the LeRobot-format contract).

---

## Architecture (v1)

```
[Generation box (GPU cloud)]
      │  publish.py --dataset grasp_v2
      ▼
[Object storage: S3 / Cloudflare R2]           ← the single source of truth
   s3://catalog/{dataset}/{version}/
      ├── data/            (LeRobot-format episodes: parquet + video chunks)
      ├── manifest.json    (episode index, sizes, checksums)
      ├── card.md          (dataset card: spec, coverage, audits)
      └── samples/         (preview videos, image grid)
      │
      ▼
[Metadata DB: one Postgres instance (managed, e.g. Neon/Supabase free tier)]
   episodes table: dataset, version, episode_id, success, failure_type,
                   randomization vector (JSONB), duration, storage path
      │
      ▼
[Web catalog (extend the existing viewer, Next.js)]
   browse datasets → filter episodes by metadata → play samples → download links
```

**Choices & rationale:**
- **Cloudflare R2 over S3 if downloads will be public/free:** zero egress fees — dataset distribution is egress-dominated, and R2 removes the scariest cost line. (S3 fine if private-only with signed URLs.)
- **Versioning = immutable prefixes + manifests.** `{dataset}/{version}/` never mutated after publish; a new generation run is a new version. Skip DVC/lakeFS for now — immutability + checksums gives 90% of the value with 0% of the tooling. Manifest records the generator git commit + config hash → every dataset is reproducible from source.
- **Postgres for episode metadata** (not files): "give me all pour episodes with spill failures under lighting level < 0.3" must be one SQL query — that filtering ability is a real product feature and demo-differentiator.
- **Delivery v1 = signed URLs + a `pip install`-able client** (`homesim-data` package: `load_dataset("grasp", "v2", split="success")` → streams from R2 into a LeRobot dataset object). A client library is cheap and *feels* like a product; a REST API can wait.

## Work packages

**WP1 — Publish pipeline (~3–4 days):** `publish.py` — runs Plan 1 audits, computes checksums, writes manifest, uploads, registers in Postgres, generates card + samples. One command, idempotent. Also: `verify.py` that re-downloads and re-checksums a version (run after every publish).
**WP2 — Metadata & filtering (~2–3 days):** schema, ingestion from manifests, the SQL views the viewer needs.
**WP3 — Catalog site (~1 week):** extend existing viewer — dataset list → card page → episode browser with metadata filters → download. Put the scenario-as-code snippet and the Plan 2 charts on each card page: infra *is* the shop window.
**WP4 — Client library (~2–3 days):** the `homesim-data` package, README with a 5-line quickstart. Publish to PyPI (or private index initially).
**WP5 — Ops hygiene (~1 day):** billing alerts, bucket lifecycle rules (expire failed uploads), backup of Postgres (it's small — pg_dump to the same bucket), a COSTS.md tracking $/dataset-version.

## Costs (steady state, current cloud prices)

- Storage: LeRobot-format episodes ≈ 1–5 MB each (video-dominated) → 3 tasks × 10k episodes ≈ 60–150 GB → **$1–3/month** on R2.
- Postgres: free tier. Catalog site: free tier (Vercel/Cloudflare Pages).
- The real money stays in generation (GPU) and training (Plan 2), which is exactly where it should be.

## Explicitly deferred (write down so nobody builds them early)

- REST API & auth/user accounts → when the first external customer asks.
- Usage metering/billing → when someone will pay.
- On-policy correction-loop serving (customers running policies in our sim) → phase 2, after E4.
- Multi-region, CDN tuning, orchestration frameworks → almost certainly never at this scale.

**Sequencing with the other plans:** WP1+WP2 as soon as Plan 1 Part A regenerates the grasp dataset (the publish pipeline should be how E1's training data is delivered — dogfood it from day one: Plan 2 must load data through the client library, never from local paths). WP3/WP4 can trail by two weeks with no cost.
