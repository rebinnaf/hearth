"use client";

import { useEffect, useMemo, useState } from "react";

type Episode = {
  episode_index: number;
  length_s: number;
  cams: string[];
  success: boolean;
  failure_mode: string;
  params: Record<string, unknown>;
};

type Manifest = {
  name: string;
  fps: number;
  total_episodes: number;
  cams: string[];
  episodes: Episode[];
};

// ?ds=<name> opens any dataset under public/data/ (our sets or external
// LeRobot datasets prepped with build_viewer_data.py)
const DEFAULT_DS = "lift-cup-demo-v2";
const DATA = `/data/${
  typeof window !== "undefined"
    ? new URLSearchParams(window.location.search).get("ds") ?? DEFAULT_DS
    : DEFAULT_DS
}`;

function rgb(c: unknown): string | null {
  if (!Array.isArray(c) || c.length !== 3) return null;
  const [r, g, b] = c.map((v) => Math.round(Number(v) * 255));
  return `rgb(${r},${g},${b})`;
}

function fmtVal(v: unknown): string {
  if (typeof v === "number") return Number.isInteger(v) ? String(v) : v.toFixed(3);
  if (Array.isArray(v)) return v.map(fmtVal).join(", ");
  if (typeof v === "object" && v !== null)
    return Object.entries(v)
      .map(([k, x]) => `${k}: ${fmtVal(x)}`)
      .join(" · ");
  return String(v);
}

export default function Browse() {
  const [manifest, setManifest] = useState<Manifest | null>(null);
  const [outcome, setOutcome] = useState("all");
  const [mode, setMode] = useState("all");
  const [texture, setTexture] = useState("all");
  const [maxScale, setMaxScale] = useState(1);
  const [open, setOpen] = useState<Episode | null>(null);

  useEffect(() => {
    fetch(`${DATA}/episodes.json`)
      .then((r) => r.json())
      .then(setManifest);
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(null);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const textures = useMemo(() => {
    if (!manifest) return [];
    const s = new Set<string>();
    for (const ep of manifest.episodes) {
      const t = ep.params?.table_texture;
      if (typeof t === "string") s.add(t);
    }
    return [...s].sort();
  }, [manifest]);

  // only offer failure modes that exist in the loaded set — the 100-ep demo
  // set is 100% success, and dead options read as broken filters
  const modes = useMemo(() => {
    if (!manifest) return [];
    return [...new Set(manifest.episodes.map((e) => e.failure_mode ?? "none"))].sort();
  }, [manifest]);

  const nFailures = useMemo(
    () => (manifest ? manifest.episodes.filter((e) => !e.success).length : 0),
    [manifest]
  );

  const filtered = useMemo(() => {
    if (!manifest) return [];
    return manifest.episodes.filter((ep) => {
      if (outcome === "success" && !ep.success) return false;
      if (outcome === "failure" && ep.success) return false;
      if (mode !== "all" && (ep.failure_mode ?? "none") !== mode) return false;
      if (texture !== "all" && ep.params?.table_texture !== texture) return false;
      const scale = Number(ep.params?.cup_scale ?? 0);
      if (scale > maxScale) return false;
      return true;
    });
  }, [manifest, outcome, mode, texture, maxScale]);

  if (!manifest) return <main>Loading…</main>;

  return (
    <main>
      <div className="browse-layout">
        <aside className="filters">
          <h3>Filters</h3>
          <div>
            <label>Outcome</label>
            <select value={outcome} onChange={(e) => setOutcome(e.target.value)}>
              <option value="all">All</option>
              <option value="success">Success</option>
              <option value="failure">Failure ({nFailures})</option>
            </select>
          </div>
          {modes.length > 1 && (
            <div>
              <label>Failure mode</label>
              <select value={mode} onChange={(e) => setMode(e.target.value)}>
                <option value="all">All</option>
                {modes.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </div>
          )}
          <div>
            <label>Table texture</label>
            <select value={texture} onChange={(e) => setTexture(e.target.value)}>
              <option value="all">All</option>
              {textures.map((t) => (
                <option key={t} value={t}>
                  {t.replace(".jpg", "")}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label>
              Cup scale ≤ {maxScale.toFixed(2)}
            </label>
            <input
              type="range"
              min={0.55}
              max={1}
              step={0.01}
              value={maxScale}
              onChange={(e) => setMaxScale(Number(e.target.value))}
            />
          </div>
          <div className="count">
            {filtered.length} / {manifest.episodes.length} episodes
          </div>
        </aside>

        <div className="grid">
          {filtered.length === 0 && (
            <div className="empty-state">
              <strong>No episodes match these filters.</strong>
              <p>
                This set contains {nFailures} failure episodes
                {nFailures === 0 && " — the 100-ep demo set is 100% success; the 5k production set carries the labeled failures"}
                .
              </p>
              <button
                className="btn"
                onClick={() => {
                  setOutcome("all");
                  setMode("all");
                  setTexture("all");
                  setMaxScale(1);
                }}
              >
                Reset filters
              </button>
            </div>
          )}
          {filtered.map((ep) => (
            <div key={ep.episode_index} className="ep-card" onClick={() => setOpen(ep)}>
              <img
                src={`${DATA}/thumbs/ep${String(ep.episode_index).padStart(5, "0")}.jpg`}
                alt={`episode ${ep.episode_index}`}
                loading="lazy"
              />
              <div className="meta">
                <span className="id">#{ep.episode_index}</span>
                {typeof ep.success === "boolean" &&
                  (ep.success ? (
                    <span className="badge ok">success</span>
                  ) : (
                    <span className="badge fail">{ep.failure_mode ?? "failure"}</span>
                  ))}
              </div>
            </div>
          ))}
        </div>
      </div>

      {open && (
        <div className="modal-back" onClick={() => setOpen(null)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <div className="head">
              <h2>
                episode {open.episode_index} · {open.length_s}s ·{" "}
                {open.success ? "success" : `failure (${open.failure_mode})`}
              </h2>
              <button className="btn" onClick={() => setOpen(null)}>
                Close
              </button>
            </div>
            <div className="videos">
              {open.cams.map((cam) => (
                <figure key={cam}>
                  <video
                    src={`${DATA}/clips/ep${String(open.episode_index).padStart(5, "0")}_${cam}.mp4`}
                    autoPlay
                    loop
                    muted
                    controls
                    playsInline
                  />
                  <figcaption>{cam}</figcaption>
                </figure>
              ))}
            </div>
            <table className="params-table">
              <tbody>
                {Object.entries(open.params ?? {}).map(([k, v]) => (
                  <tr key={k}>
                    <td>{k}</td>
                    <td>
                      {k === "cup_color_rgb" && rgb(v) ? (
                        <>
                          <span className="swatch" style={{ background: rgb(v)! }} />
                          {fmtVal(v)}
                        </>
                      ) : (
                        fmtVal(v)
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </main>
  );
}
