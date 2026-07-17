"use client";

import { useEffect, useState } from "react";

type Entry = {
  id: string;
  episodes: number;
  frames: number;
  fps: number;
  cams: string[];
  labeled: boolean;
  failures: number;
  has_params: boolean;
  audit?: { rejection_rate: number; warn: number; label_flags: number } | null;
};

const TITLES: Record<string, string> = {
  "lift-cup-demo-v2": "hearth · lift-cup demo v2 — kitchen scenes",
  "lift-cup-100ep": "hearth · lift-cup v1 (pre-realism)",
  "cmu-franka-exploration": "external · CMU Franka exploration (real robot)",
};

export default function DatasetList() {
  const [items, setItems] = useState<Entry[]>([]);

  useEffect(() => {
    fetch("/data/index.json")
      .then((r) => r.json())
      .then((d) => setItems(d.datasets ?? []));
  }, []);

  if (!items.length) return null;

  return (
    <section className="card" id="datasets">
      <h2>Browsable datasets</h2>
      <table>
        <thead>
          <tr>
            <th>Dataset</th>
            <th>Episodes</th>
            <th>Frames</th>
            <th>Cams @ fps</th>
            <th>Labels</th>
            <th>World params</th>
            <th>Audit</th>
          </tr>
        </thead>
        <tbody>
          {items.map((d) => (
            <tr key={d.id}>
              <td>
                <a href={`/browse?ds=${d.id}`} style={{ color: "var(--accent)" }}>
                  {TITLES[d.id] ?? d.id}
                </a>
              </td>
              <td>{d.episodes}</td>
              <td>{d.frames.toLocaleString()}</td>
              <td>
                {d.cams.length} @ {d.fps}
              </td>
              <td>{d.labeled ? `✓ (${d.failures} failures)` : "—"}</td>
              <td>{d.has_params ? "✓ full record" : "—"}</td>
              <td>
                {d.audit
                  ? `✓ ${(100 * d.audit.rejection_rate).toFixed(0)}% rejected` +
                    (d.audit.warn ? ` · ${d.audit.warn} warn` : "")
                  : "—"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p style={{ marginTop: 10, color: "var(--text-dim)", fontSize: "0.85rem" }}>
        The viewer opens any LeRobotDataset v3 — external sets prepped with{" "}
        <code>build_viewer_data.py</code> appear here automatically. Note what the
        hearth columns carry that typical public sets don&apos;t.
      </p>
    </section>
  );
}
