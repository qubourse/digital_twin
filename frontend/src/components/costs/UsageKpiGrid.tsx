import type { UsageSummaryResponse } from "../../api";
import { formatTokens, formatUsd } from "./usageLabels";

type Props = {
  summary: UsageSummaryResponse;
};

export default function UsageKpiGrid({ summary }: Props) {
  const items = [
    { label: "Coût total", value: formatUsd(summary.total_cost_usd) },
    { label: "Tokens", value: formatTokens(summary.total_tokens) },
    { label: "Requêtes", value: String(summary.request_count) },
    {
      label: "Latence moy.",
      value: `${summary.avg_duration_ms.toFixed(0)} ms`,
    },
  ];

  return (
    <div className="costKpiGrid" role="list">
      {items.map(({ label, value }) => (
        <div key={label} className="costKpi" role="listitem">
          <span className="costKpiLabel">{label}</span>
          <span className="costKpiValue">{value}</span>
        </div>
      ))}
    </div>
  );
}
