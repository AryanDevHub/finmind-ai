import { useReducedMotion } from "framer-motion";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { formatCompactINR, formatINR } from "@/lib/format";
import type { DailySpendPoint } from "@/lib/metrics";
import { AXIS, ChartTooltip, GRID } from "./ChartTooltip";

/** Daily spending bar chart with anomaly/spike highlighting. */
export function DailySpendBars({ data }: { data: readonly DailySpendPoint[] }) {
  const reduce = useReducedMotion();
  return (
    <div className="h-[220px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data as DailySpendPoint[]} margin={{ top: 8, right: 4, left: -8, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke={GRID} />
          <XAxis dataKey="date" {...AXIS} interval="preserveStartEnd" minTickGap={28} />
          <YAxis {...AXIS} tickFormatter={formatCompactINR} width={52} />
          <Tooltip
            cursor={{ fill: "rgba(255,255,255,0.04)", radius: 6 }}
            content={
              <ChartTooltip
                rows={(e) => {
                  const pt = data.find((d) => d.date === e.name);
                  return {
                    name: pt?.isSpike ? "Spending Spike" : "Daily Spend",
                    value: formatINR(Number(e.value)),
                    color: pt?.isSpike ? "#F59E0B" : "#10B981",
                  };
                }}
              />
            }
          />
          <Bar dataKey="amount" radius={[4, 4, 0, 0]} maxBarSize={18} isAnimationActive={!reduce} animationDuration={700}>
            {data.map((entry) => (
              <Cell key={entry.isoDate} fill={entry.isSpike ? "#F59E0B" : "#10B981"} fillOpacity={entry.isSpike ? 0.95 : 0.75} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
