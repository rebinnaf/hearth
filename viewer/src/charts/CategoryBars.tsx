import { Box, Heading } from "@chakra-ui/react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { c, chartColors } from "../theme";

export function CategoryBars({ title, data }: { title: string; data: [string, number][] }) {
  const rows = data.map(([name, value]) => ({ name, value }));
  return (
    <Box bg={c.panel} borderWidth="1px" borderColor={c.border} borderRadius="lg" p={4}>
      <Heading size="sm" mb={3} color={c.text}>
        {title}
      </Heading>
      <ResponsiveContainer width="100%" height={Math.max(160, rows.length * 34)}>
        <BarChart data={rows} layout="vertical" margin={{ left: 8, right: 16 }}>
          <CartesianGrid horizontal={false} stroke={c.border} />
          <XAxis type="number" stroke={c.textDim} fontSize={11} allowDecimals={false} />
          <YAxis
            type="category"
            dataKey="name"
            stroke={c.textDim}
            fontSize={11}
            width={130}
            tickLine={false}
          />
          <Tooltip
            cursor={{ fill: c.panelHi }}
            contentStyle={{ background: c.panelHi, border: `1px solid ${c.border}`, color: c.text }}
          />
          <Bar dataKey="value" radius={[0, 4, 4, 0]}>
            {rows.map((_, i) => (
              <Cell key={i} fill={chartColors[i % chartColors.length]} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </Box>
  );
}
