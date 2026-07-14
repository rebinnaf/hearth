"use client";

import { useState } from "react";

/* Chart colors validated against surface #16191e (dataviz six-checks):
   series #3987e5 · ok #199e70 · fail #e66767 — green/red pair sits in the
   CVD floor band, so outcome is never color-alone (marker shape + labels). */
export const SERIES = "#3987e5";
export const OK = "#199e70";
export const FAIL = "#e66767";
const INK_MUTED = "#9aa2ad";
const GRID = "#262b33";

type Tip = { x: number; y: number; lines: string[] } | null;

function useTip(): [Tip, (t: Tip) => void] {
  return useState<Tip>(null);
}

function TipBox({ tip }: { tip: Tip }) {
  if (!tip) return null;
  return (
    <div
      style={{
        position: "absolute",
        left: tip.x,
        top: tip.y,
        transform: "translate(-50%, calc(-100% - 10px))",
        background: "#0e1013",
        border: `1px solid ${GRID}`,
        borderRadius: 8,
        padding: "6px 10px",
        fontSize: 12,
        pointerEvents: "none",
        whiteSpace: "nowrap",
        zIndex: 5,
      }}
    >
      {tip.lines.map((l, i) => (
        <div key={i} style={{ color: i === 0 ? "#e8eaed" : INK_MUTED }}>
          {l}
        </div>
      ))}
    </div>
  );
}

/* rounded-top bar path, flat baseline end (data-end rounding only) */
function barPath(x: number, y: number, w: number, h: number, r: number) {
  const rr = Math.min(r, w / 2, h);
  return `M${x},${y + h} L${x},${y + rr} Q${x},${y} ${x + rr},${y} L${x + w - rr},${y} Q${x + w},${y} ${x + w},${y + rr} L${x + w},${y + h} Z`;
}

export function Histogram({
  title,
  values,
  bins = 14,
  unit = "",
  fmt = (v: number) => v.toFixed(2),
}: {
  title: string;
  values: number[];
  bins?: number;
  unit?: string;
  fmt?: (v: number) => string;
}) {
  const [tip, setTip] = useTip();
  const W = 340;
  const H = 190;
  const P = { l: 30, r: 8, t: 10, b: 22 };
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const span = hi - lo || 1;
  const counts = new Array(bins).fill(0);
  for (const v of values) {
    counts[Math.min(bins - 1, Math.floor(((v - lo) / span) * bins))]++;
  }
  const maxC = Math.max(...counts);
  const pw = W - P.l - P.r;
  const ph = H - P.t - P.b;
  const bw = pw / bins;

  return (
    <div className="chart">
      <h3>{title}</h3>
      <div style={{ position: "relative" }}>
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title}>
          {[0.5, 1].map((f) => (
            <g key={f}>
              <line
                x1={P.l}
                x2={W - P.r}
                y1={P.t + ph * (1 - f)}
                y2={P.t + ph * (1 - f)}
                stroke={GRID}
                strokeWidth={1}
              />
              <text x={P.l - 6} y={P.t + ph * (1 - f) + 4} textAnchor="end" fontSize={10} fill={INK_MUTED}>
                {Math.round(maxC * f)}
              </text>
            </g>
          ))}
          <line x1={P.l} x2={W - P.r} y1={P.t + ph} y2={P.t + ph} stroke={GRID} strokeWidth={1} />
          {counts.map((c, i) => {
            const h = (c / maxC) * ph;
            const x = P.l + i * bw + 1;
            return (
              <path
                key={i}
                d={c > 0 ? barPath(x, P.t + ph - h, bw - 2, h, 4) : ""}
                fill={SERIES}
                onMouseMove={(e) => {
                  const r = (e.currentTarget.ownerSVGElement as SVGSVGElement).getBoundingClientRect();
                  setTip({
                    x: ((x + bw / 2) / W) * r.width,
                    y: ((P.t + ph - h) / H) * r.height,
                    lines: [
                      `${c} episodes`,
                      `${fmt(lo + (i / bins) * span)}–${fmt(lo + ((i + 1) / bins) * span)}${unit}`,
                    ],
                  });
                }}
                onMouseLeave={() => setTip(null)}
              />
            );
          })}
          <text x={P.l} y={H - 6} fontSize={10} fill={INK_MUTED}>
            {fmt(lo)}
            {unit}
          </text>
          <text x={W - P.r} y={H - 6} textAnchor="end" fontSize={10} fill={INK_MUTED}>
            {fmt(hi)}
            {unit}
          </text>
        </svg>
        <TipBox tip={tip} />
      </div>
    </div>
  );
}

export function CategoryBars({ title, data }: { title: string; data: [string, number][] }) {
  const [tip, setTip] = useTip();
  const W = 340;
  const rowH = 24;
  const P = { l: 8, r: 40, t: 4, b: 4 };
  const H = P.t + P.b + data.length * rowH;
  const maxV = Math.max(...data.map(([, v]) => v));
  const pw = W - P.l - P.r;

  return (
    <div className="chart">
      <h3>{title}</h3>
      <div style={{ position: "relative" }}>
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title}>
          {data.map(([k, v], i) => {
            const y = P.t + i * rowH;
            const w = (v / maxV) * pw;
            return (
              <g
                key={k}
                onMouseMove={(e) => {
                  const r = (e.currentTarget.ownerSVGElement as SVGSVGElement).getBoundingClientRect();
                  setTip({ x: ((P.l + w) / W) * r.width, y: (y / H) * r.height, lines: [`${v} episodes`, k] });
                }}
                onMouseLeave={() => setTip(null)}
              >
                <rect x={P.l} y={y + 4} width={w} height={rowH - 10} rx={4} fill={SERIES} />
                <text x={P.l + 6} y={y + rowH / 2 + 4} fontSize={11} fill="#0e1013" fontWeight={600}>
                  {k}
                </text>
                <text x={P.l + w + 6} y={y + rowH / 2 + 4} fontSize={11} fill={INK_MUTED}>
                  {v}
                </text>
              </g>
            );
          })}
        </svg>
        <TipBox tip={tip} />
      </div>
    </div>
  );
}

export function SpawnScatter({
  title,
  pts,
}: {
  title: string;
  pts: { x: number; y: number; ok: boolean; ep: number }[];
}) {
  const [tip, setTip] = useTip();
  const W = 340;
  const H = 260;
  const P = 26;
  const xs = pts.map((p) => p.x);
  const ys = pts.map((p) => p.y);
  const lo = { x: Math.min(...xs), y: Math.min(...ys) };
  const hi = { x: Math.max(...xs), y: Math.max(...ys) };
  const sx = (v: number) => P + ((v - lo.x) / (hi.x - lo.x || 1)) * (W - 2 * P);
  const sy = (v: number) => H - P - ((v - lo.y) / (hi.y - lo.y || 1)) * (H - 2 * P);
  const nFail = pts.filter((p) => !p.ok).length;

  return (
    <div className="chart">
      <h3>{title}</h3>
      <div className="legend">
        <span>
          <svg width={12} height={12}>
            <circle cx={6} cy={6} r={4} fill={OK} />
          </svg>{" "}
          success ({pts.length - nFail})
        </span>
        <span>
          <svg width={12} height={12}>
            <path d="M2,2 L10,10 M10,2 L2,10" stroke={FAIL} strokeWidth={2.5} />
          </svg>{" "}
          failure ({nFail})
        </span>
      </div>
      <div style={{ position: "relative" }}>
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title}>
          <rect x={P} y={P} width={W - 2 * P} height={H - 2 * P} fill="none" stroke={GRID} />
          {pts.map((p) => {
            const cx = sx(p.x);
            const cy = sy(p.y);
            const hover = {
              onMouseMove: (e: React.MouseEvent<SVGElement>) => {
                const r = (e.currentTarget.ownerSVGElement as SVGSVGElement).getBoundingClientRect();
                setTip({
                  x: (cx / W) * r.width,
                  y: (cy / H) * r.height,
                  lines: [`episode ${p.ep}`, `x ${p.x.toFixed(3)} · y ${p.y.toFixed(3)}`, p.ok ? "success" : "failure"],
                });
              },
              onMouseLeave: () => setTip(null),
            };
            return p.ok ? (
              <circle key={p.ep} cx={cx} cy={cy} r={4} fill={OK} fillOpacity={0.85} {...hover} />
            ) : (
              <path
                key={p.ep}
                d={`M${cx - 4},${cy - 4} L${cx + 4},${cy + 4} M${cx + 4},${cy - 4} L${cx - 4},${cy + 4}`}
                stroke={FAIL}
                strokeWidth={2.5}
                {...hover}
              />
            );
          })}
          <text x={P} y={H - 8} fontSize={10} fill={INK_MUTED}>
            x {lo.x.toFixed(2)} m
          </text>
          <text x={W - P} y={H - 8} textAnchor="end" fontSize={10} fill={INK_MUTED}>
            {hi.x.toFixed(2)} m
          </text>
        </svg>
        <TipBox tip={tip} />
      </div>
    </div>
  );
}
