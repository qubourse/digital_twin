import { useCallback, useEffect, useMemo, useState } from "react";
import CostDailyChart from "../components/costs/CostDailyChart";
import UsageByOperationChart from "../components/costs/UsageByOperationChart";
import UsageEventsTable from "../components/costs/UsageEventsTable";
import UsageKpiGrid from "../components/costs/UsageKpiGrid";
import {
  fetchUsageDaily,
  fetchUsageEvents,
  fetchUsageSummary,
  type DailyUsagePoint,
  type UsageEventItem,
  type UsageSummaryResponse,
} from "../api";

type PeriodDays = 7 | 30 | 90;

function rangeForDays(days: PeriodDays): { from: string; to: string } {
  const to = new Date();
  const from = new Date();
  from.setDate(from.getDate() - days);
  return { from: from.toISOString(), to: to.toISOString() };
}

const PERIOD_OPTIONS: { days: PeriodDays; label: string }[] = [
  { days: 7, label: "7 jours" },
  { days: 30, label: "30 jours" },
  { days: 90, label: "90 jours" },
];

export default function CoutsPage() {
  const [period, setPeriod] = useState<PeriodDays>(30);
  const range = useMemo(() => rangeForDays(period), [period]);

  const [summary, setSummary] = useState<UsageSummaryResponse | null>(null);
  const [daily, setDaily] = useState<DailyUsagePoint[]>([]);
  const [events, setEvents] = useState<UsageEventItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [s, d, e] = await Promise.all([
        fetchUsageSummary(range),
        fetchUsageDaily(range),
        fetchUsageEvents(range, { limit: 50 }),
      ]);
      setSummary(s);
      setDaily(d);
      setEvents(e.items);
    } catch (err) {
      setSummary(null);
      setDaily([]);
      setEvents([]);
      setError(err instanceof Error ? err.message : "Erreur inconnue");
    } finally {
      setLoading(false);
    }
  }, [range]);

  useEffect(() => {
    void load();
  }, [load]);

  const isEmpty = !loading && summary?.request_count === 0;

  return (
    <>
      <section className="card">
        <div className="cardHead">
          <div>
            <h2>Monitoring coûts IA</h2>
            <p className="hint">
              Suivi des tokens et coûts estimés (chat, embeddings, vision).
            </p>
          </div>
          <div className="costHeadActions">
            <div className="costPeriodPills" role="group" aria-label="Période">
              {PERIOD_OPTIONS.map(({ days, label }) => (
                <button
                  key={days}
                  type="button"
                  className={period === days ? "pill pillActive" : "pill"}
                  onClick={() => setPeriod(days)}
                >
                  {label}
                </button>
              ))}
            </div>
            <button
              type="button"
              className="btnSecondary"
              onClick={() => void load()}
              disabled={loading}
            >
              Rafraîchir
            </button>
          </div>
        </div>

        {error ? (
          <p className="error" role="alert">
            {error}
          </p>
        ) : loading ? (
          <p className="hint">Chargement…</p>
        ) : isEmpty ? (
          <p className="hint">
            Aucun appel IA enregistré — discutez ou enrichissez la knowledge pour
            alimenter ce tableau de bord.
          </p>
        ) : summary ? (
          <UsageKpiGrid summary={summary} />
        ) : null}
      </section>

      {!error && !loading && !isEmpty && (
        <div className="costDashboardGrid">
          <section className="card">
            <h3 className="costSectionTitle">Coût et tokens par jour</h3>
            <CostDailyChart data={daily} />
          </section>
          <section className="card">
            <h3 className="costSectionTitle">Répartition par opération</h3>
            <UsageByOperationChart data={summary?.by_operation ?? []} />
          </section>
          <section className="card costEventsCard">
            <h3 className="costSectionTitle">Derniers appels</h3>
            <UsageEventsTable events={events} />
          </section>
        </div>
      )}
    </>
  );
}
