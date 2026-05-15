import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { DailyUsagePoint } from "../../api";
import { formatUsd } from "./usageLabels";

type Props = {
  data: DailyUsagePoint[];
};

export default function CostDailyChart({ data }: Props) {
  if (data.length === 0) {
    return <p className="hint">Aucune donnée sur la période sélectionnée.</p>;
  }

  const chartData = data.map((d) => ({
    ...d,
    label: d.date.slice(5),
  }));

  return (
    <div className="costChartWrap">
      <ResponsiveContainer width="100%" height={280}>
        <ComposedChart data={chartData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
          <XAxis dataKey="label" tick={{ fontSize: 12 }} stroke="var(--muted)" />
          <YAxis
            yAxisId="cost"
            tick={{ fontSize: 12 }}
            stroke="var(--muted)"
            tickFormatter={(v) => `$${Number(v).toFixed(3)}`}
          />
          <YAxis
            yAxisId="tokens"
            orientation="right"
            tick={{ fontSize: 12 }}
            stroke="var(--muted)"
          />
          <Tooltip
            contentStyle={{
              background: "var(--surface)",
              border: "1px solid var(--border)",
              borderRadius: 8,
            }}
            formatter={(value, name) => {
              const v = Number(value);
              if (name === "cost_usd") return [formatUsd(v), "Coût"];
              if (name === "tokens") return [v.toLocaleString("fr-FR"), "Tokens"];
              return [v, String(name)];
            }}
            labelFormatter={(label) => `Date : ${label}`}
          />
          <Legend />
          <Bar
            yAxisId="tokens"
            dataKey="tokens"
            name="Tokens"
            fill="color-mix(in srgb, var(--accent) 35%, transparent)"
            radius={[4, 4, 0, 0]}
          />
          <Line
            yAxisId="cost"
            type="monotone"
            dataKey="cost_usd"
            name="Coût (USD)"
            stroke="var(--accent)"
            strokeWidth={2}
            dot={{ r: 3 }}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
