"use client";

import { useEffect, useMemo, useState } from "react";
import { CategoryBars, Histogram, SpawnScatter } from "./charts";

type Episode = {
  episode_index: number;
  length_s: number;
  success: boolean;
  failure_mode: string;
  outcome?: string;
  audit?: { verdict: string; flags: string[] };
  params: Record<string, unknown>;
};

type IndexEntry = {
  id: string;
  labeled: boolean;
  audit?: { rejection_rate: number; warn: number; label_flags: number } | null;
};

const DEFAULT_DS = "lift-cup-demo-v2";

export default function Stats() {
  const [datasets, setDatasets] = useState<IndexEntry[]>([]);
  const [dsId, setDsId] = useState<string | null>(null);
  const [eps, setEps] = useState<Episode[] | null>(null);

  useEffect(() => {
    const fromUrl = new URLSearchParams(window.location.search).get("d");
    fetch("/data/index.json")
      .then((r) => r.json())
      .then((d) => {
        const items: IndexEntry[] = d.datasets ?? [];
        setDatasets(items);
        const pick =
          items.find((x) => x.id === fromUrl)?.id ??
          items.find((x) => x.id === DEFAULT_DS)?.id ??
          items[0]?.id ??
          null;
        setDsId(pick);
      });
  }, []);

  useEffect(() => {
    if (!dsId) return;
    setEps(null);
    fetch(`/data/${dsId}/episodes.json`)
      .then((r) => r.json())
      .then((m) => setEps(m.episodes));
  }, [dsId]);

  const audit = datasets.find((x) => x.id === dsId)?.audit ?? null;

  const d = useMemo(() => {
    if (!eps) return null;
    const num = (k: string) => eps.map((e) => Number(e.params?.[k])).filter((v) => !Number.isNaN(v));
    const catCount = (get: (e: Episode) => unknown): [string, number][] => {
      const m = new Map<string, number>();
      for (const e of eps) {
        const v = get(e);
        if (typeof v === "string" && v) m.set(v, (m.get(v) ?? 0) + 1);
      }
      return [...m.entries()].sort((a, b) => b[1] - a[1]);
    };
    const textures = catCount((e) => {
      const t = e.params?.table_texture;
      return typeof t === "string" ? t.replace(".jpg", "") : undefined;
    });
    const hdris = catCount((e) => {
      const h = e.params?.hdri;
      return typeof h === "string" ? h.replace(/_4k\.(hdr|exr)$/, "") : undefined;
    });
    const failureModes = catCount((e) => e.failure_mode);
    const outcomes = catCount((e) => e.outcome);
    const strategies = catCount((e) => e.params?.strategy);
    const tablecloth = catCount((e) =>
      typeof e.params?.tablecloth === "boolean" ? (e.params.tablecloth ? "tablecloth" : "hard surface") : undefined
    );
    const spawn = eps
      .filter((e) => Array.isArray(e.params?.cup_pos_xy))
      .map((e) => ({
        x: Number((e.params!.cup_pos_xy as number[])[0]),
        y: Number((e.params!.cup_pos_xy as number[])[1]),
        ok: e.success,
        ep: e.episode_index,
      }));
    const light = eps
      .map((e) => (e.params?.light as Record<string, number> | undefined)?.color_temp_k)
      .filter((v): v is number => typeof v === "number");
    const labeled = eps.filter((e) => typeof e.success === "boolean");
    return {
      n: eps.length,
      okPct: labeled.length ? (100 * labeled.filter((e) => e.success).length) / labeled.length : null,
      meanLen: eps.reduce((s, e) => s + e.length_s, 0) / eps.length,
      scale: num("cup_scale"),
      mass: num("cup_mass_kg"),
      friction: num("cup_friction_static"),
      textures,
      hdris,
      failureModes,
      outcomes,
      strategies,
      tablecloth,
      spawn,
      light,
    };
  }, [eps]);

  if (!d)
    return (
      <main>
        <h1 style={{ fontSize: "1.5rem", marginBottom: 6 }}>Dataset statistics</h1>
        <p style={{ color: "var(--text-dim)" }}>Loading…</p>
      </main>
    );

  return (
    <main>
      <h1 style={{ fontSize: "1.5rem", marginBottom: 6 }}>Dataset statistics</h1>
      <p style={{ color: "var(--text-dim)", marginBottom: 12 }}>
        Computed live from the loaded set&apos;s per-episode randomization record — every
        distribution below is also a filter dimension in the browser.
      </p>

      {datasets.length > 1 && (
        <p style={{ marginBottom: 20 }}>
          <label htmlFor="ds-pick" style={{ color: "var(--text-dim)", marginRight: 8 }}>
            Dataset:
          </label>
          <select
            id="ds-pick"
            value={dsId ?? ""}
            onChange={(e) => {
              const id = e.target.value;
              window.history.replaceState(null, "", `?d=${id}`);
              setDsId(id);
            }}
          >
            {datasets.map((x) => (
              <option key={x.id} value={x.id}>
                {x.id}
              </option>
            ))}
          </select>
        </p>
      )}

      <div className="stat-row">
        <div className="stat">
          <div className="v">{d.n}</div>
          <div className="k">episodes in this set</div>
        </div>
        <div className="stat">
          <div className="v">{d.okPct === null ? "—" : `${d.okPct.toFixed(0)}%`}</div>
          <div className="k">success rate</div>
        </div>
        <div className="stat">
          <div className="v">{d.meanLen.toFixed(1)} s</div>
          <div className="k">mean episode length</div>
        </div>
        <div className="stat">
          <div className="v">{audit ? `${(100 * audit.rejection_rate).toFixed(1)}%` : "—"}</div>
          <div className="k">
            {audit
              ? `audit rejection rate (${audit.warn} warn / ${audit.label_flags} label flags)`
              : "not audited yet"}
          </div>
        </div>
      </div>

      <div className="charts-grid">
        {d.spawn.length > 0 && (
          <SpawnScatter title="Cup spawn position (m, env-local) by outcome" pts={d.spawn} />
        )}
        {d.outcomes.length > 0 && <CategoryBars title="Observed outcome" data={d.outcomes} />}
        {d.failureModes.length > 1 && (
          <CategoryBars title="Injected failure mode" data={d.failureModes} />
        )}
        {d.strategies.length > 1 && <CategoryBars title="Grasp strategy" data={d.strategies} />}
        {d.tablecloth.length > 1 && <CategoryBars title="Table surface" data={d.tablecloth} />}
        {d.hdris.length > 0 && <CategoryBars title="Episodes per kitchen backdrop (HDRI)" data={d.hdris} />}
        {d.textures.length > 0 && <CategoryBars title="Episodes per table texture" data={d.textures} />}
        {d.scale.length > 0 && <Histogram title="Cup scale" values={d.scale} />}
        {d.mass.length > 0 && <Histogram title="Cup mass (kg)" values={d.mass} unit=" kg" />}
        {d.friction.length > 0 && <Histogram title="Static friction (cup)" values={d.friction} />}
        {d.light.length > 0 && (
          <Histogram
            title="Key-light color temperature (K)"
            values={d.light}
            fmt={(v) => String(Math.round(v))}
            unit=" K"
          />
        )}
      </div>
    </main>
  );
}
