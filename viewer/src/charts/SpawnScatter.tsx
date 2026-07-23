import { Box, Heading } from "@chakra-ui/react";
import {
  CartesianGrid,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";
import { c } from "../theme";

export type SpawnPt = { x: number; y: number; ok: boolean; ep: number };

export function SpawnScatter({ title, pts }: { title: string; pts: SpawnPt[] }) {
  const ok = pts.filter((p) => p.ok);
  const fail = pts.filter((p) => !p.ok);
  return (
    <Box bg={c.panel} borderWidth="1px" borderColor={c.border} borderRadius="lg" p={4}>
      <Heading size="sm" mb={3} color={c.text}>
        {title}
      </Heading>
      <ResponsiveContainer width="100%" height={260}>
        <ScatterChart margin={{ left: -8, right: 8, top: 8, bottom: 8 }}>
          <CartesianGrid stroke={c.border} />
          <XAxis
            type="number"
            dataKey="x"
            name="x"
            stroke={c.textDim}
            fontSize={11}
            tickFormatter={(v) => v.toFixed(2)}
          />
          <YAxis
            type="number"
            dataKey="y"
            name="y"
            stroke={c.textDim}
            fontSize={11}
            tickFormatter={(v) => v.toFixed(2)}
          />
          <ZAxis range={[30, 30]} />
          <Tooltip
            cursor={{ stroke: c.border }}
            contentStyle={{ background: c.panelHi, border: `1px solid ${c.border}`, color: c.text }}
          />
          <Scatter name="success" data={ok} fill={c.ok} fillOpacity={0.7} />
          <Scatter name="failure" data={fail} fill={c.fail} fillOpacity={0.85} />
        </ScatterChart>
      </ResponsiveContainer>
    </Box>
  );
}
