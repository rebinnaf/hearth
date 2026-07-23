// Fixed dark palette shared across the app. Kept as plain hex so components can
// use them directly (bg={c.panel}) without depending on color-mode wiring.
export const c = {
  bg: "#0e0f13",
  panel: "#16181f",
  panelHi: "#1c1f28",
  border: "#262a35",
  text: "#e6e8ee",
  textDim: "#9aa0ad",
  accent: "#6ea8fe",
  ok: "#37d399",
  fail: "#f47272",
} as const;

// Recharts categorical palette (brand-neutral, distinguishable in dark).
export const chartColors = [
  "#6ea8fe",
  "#37d399",
  "#f4a261",
  "#c792ea",
  "#f47272",
  "#5ec8d8",
  "#e6c07b",
  "#8fbcbb",
];
