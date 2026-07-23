import { Box, Heading } from "@chakra-ui/react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { c } from "../theme";

// Bin a numeric array into `bins` buckets and render a histogram.
export function Histogram({
  title,
  values,
  bins = 12,
  unit = "",
  fmt = (v: number) => v.toFixed(2),
}: {
  title: string;
  values: number[];
  bins?: number;
  unit?: string;
  fmt?: (v: number) => string;
}) {
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const span = hi - lo || 1;
  const width = span / bins;
  const counts = new Array(bins).fill(0);
  for (const v of values) {
    const idx = Math.min(bins - 1, Math.floor((v - lo) / width));
    counts[idx] += 1;
  }
  const rows = counts.map((count, i) => ({
    label: `${fmt(lo + i * width)}${unit}`,
    count,
  }));

  return (
    <Box bg={c.panel} borderWidth="1px" borderColor={c.border} borderRadius="lg" p={4}>
      <Heading size="sm" mb={3} color={c.text}>
        {title}
      </Heading>
      <ResponsiveContainer width="100%" height={200}>
        <BarChart data={rows} margin={{ left: -12, right: 8 }}>
          <CartesianGrid vertical={false} stroke={c.border} />
          <XAxis dataKey="label" stroke={c.textDim} fontSize={10} interval={1} />
          <YAxis stroke={c.textDim} fontSize={11} allowDecimals={false} />
          <Tooltip
            cursor={{ fill: c.panelHi }}
            contentStyle={{ background: c.panelHi, border: `1px solid ${c.border}`, color: c.text }}
          />
          <Bar dataKey="count" fill={c.accent} radius={[3, 3, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </Box>
  );
}
