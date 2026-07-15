"use client";

import { useEffect, useMemo, useState } from "react";
import { CategoryBars, Histogram, SpawnScatter } from "./charts";

type Episode = {
  episode_index: number;
  length_s: number;
  success: boolean;
  failure_mode: string;
  params: Record<string, unknown>;
};

const DATA = "/data/lift-cup-demo-v2";

export default function Stats() {
  const [eps, setEps] = useState<Episode[] | null>(null);

  useEffect(() => {
    fetch(`${DATA}/episodes.json`)
      .then((r) => r.json())
      .then((m) => setEps(m.episodes));
  }, []);

  const d = useMemo(() => {
    if (!eps) return null;
    const num = (k: string) => eps.map((e) => Number(e.params?.[k])).filter((v) => !Number.isNaN(v));
    const textures = new Map<string, number>();
    for (const e of eps) {
      const t = e.params?.table_texture;
      if (typeof t === "string") {
        const k = t.replace(".jpg", "");
        textures.set(k, (textures.get(k) ?? 0) + 1);
      }
    }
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
    return {
      n: eps.length,
      okPct: (100 * eps.filter((e) => e.success).length) / eps.length,
      meanLen: eps.reduce((s, e) => s + e.length_s, 0) / eps.length,
      scale: num("cup_scale"),
      mass: num("cup_mass_kg"),
      friction: num("cup_friction_static"),
      textures: [...textures.entries()].sort((a, b) => b[1] - a[1]) as [string, number][],
      spawn,
      light,
    };
  }, [eps]);

  if (!d) return <main>Loading…</main>;

  return (
    <main>
      <h1 style={{ fontSize: "1.5rem", marginBottom: 6 }}>Dataset statistics</h1>
      <p style={{ color: "var(--text-dim)", marginBottom: 20 }}>
        Computed live from the loaded set&apos;s per-episode randomization record — every
        distribution below is also a filter dimension in the browser.
      </p>

      <div className="stat-row">
        <div className="stat">
          <div className="v">{d.n}</div>
          <div className="k">episodes in this set</div>
        </div>
        <div className="stat">
          <div className="v">{d.okPct.toFixed(0)}%</div>
          <div className="k">success rate</div>
        </div>
        <div className="stat">
          <div className="v">{d.meanLen.toFixed(1)} s</div>
          <div className="k">mean episode length</div>
        </div>
        <div className="stat">
          <div className="v">10</div>
          <div className="k">randomization axes</div>
        </div>
      </div>

      <div className="charts-grid">
        <SpawnScatter title="Cup spawn position (m, env-local) by outcome" pts={d.spawn} />
        <CategoryBars title="Episodes per table texture" data={d.textures} />
        <Histogram title="Cup scale" values={d.scale} />
        <Histogram title="Cup mass (kg)" values={d.mass} unit=" kg" />
        <Histogram title="Static friction (cup)" values={d.friction} />
        <Histogram
          title="Key-light color temperature (K)"
          values={d.light}
          fmt={(v) => String(Math.round(v))}
          unit=" K"
        />
      </div>
    </main>
  );
}
