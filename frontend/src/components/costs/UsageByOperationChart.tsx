import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";

import type { UsageOperationBreakdown } from "../../api";
import { formatUsd, operationLabel } from "./usageLabels";

const COLORS = [
  "var(--accent)",
  "color-mix(in srgb, var(--accent) 65%, var(--text))",
  "color-mix(in srgb, var(--accent) 40%, var(--muted))",
  "var(--muted)",
];

type Props = {
  data: UsageOperationBreakdown[];
};

export default function UsageByOperationChart({ data }: Props) {
  if (data.length === 0) {
    return <p className="hint">Aucune répartition par opération.</p>;
  }

  const chartData = data.map((d) => ({
    name: operationLabel(d.operation),
    value: d.cost_usd,
    tokens: d.tokens,
    count: d.count,
  }));

  return (
    <div className="costChartWrap costChartWrapCompact">
      <ResponsiveContainer width="100%" height={240}>
        <PieChart>
          <Pie
            data={chartData}
            dataKey="value"
            nameKey="name"
            cx="50%"
            cy="50%"
            innerRadius={50}
            outerRadius={80}
            paddingAngle={2}
          >
            {chartData.map((_, index) => (
              <Cell key={index} fill={COLORS[index % COLORS.length]} />
            ))}
          </Pie>
          <Tooltip
            contentStyle={{
              background: "var(--surface)",
              border: "1px solid var(--border)",
              borderRadius: 8,
            }}
            formatter={(value, _name, item) => {
              const payload = item?.payload as { tokens?: number; count?: number };
              return [
                `${formatUsd(Number(value))} · ${payload?.tokens ?? 0} tokens · ${payload?.count ?? 0} req.`,
                item?.name ?? "",
              ];
            }}
          />
        </PieChart>
      </ResponsiveContainer>
      <ul className="costLegend">
        {chartData.map((d, i) => (
          <li key={d.name}>
            <span
              className="costLegendSwatch"
              style={{ background: COLORS[i % COLORS.length] }}
            />
            {d.name} — {formatUsd(d.value)}
          </li>
        ))}
      </ul>
    </div>
  );
}
