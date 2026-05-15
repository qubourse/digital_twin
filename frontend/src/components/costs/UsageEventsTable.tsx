import type { UsageEventItem } from "../../api";
import { formatTokens, formatUsd, operationLabel } from "./usageLabels";

type Props = {
  events: UsageEventItem[];
};

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString("fr-FR", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function UsageEventsTable({ events }: Props) {
  if (events.length === 0) {
    return (
      <p className="hint">
        Aucun appel IA enregistré — discutez ou enrichissez la knowledge pour voir
        l’historique.
      </p>
    );
  }

  return (
    <div className="costTableWrap">
      <table className="costTable">
        <thead>
          <tr>
            <th>Date</th>
            <th>Opération</th>
            <th>Modèle</th>
            <th>Tokens</th>
            <th>Coût</th>
            <th>Durée</th>
          </tr>
        </thead>
        <tbody>
          {events.map((e) => (
            <tr key={e.id}>
              <td>{formatDate(e.created_at)}</td>
              <td>{operationLabel(e.operation)}</td>
              <td className="costTableModel">{e.model}</td>
              <td>{formatTokens(e.total_tokens)}</td>
              <td>{formatUsd(e.cost_usd)}</td>
              <td>{e.duration_ms.toFixed(0)} ms</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
