import { useCallback, useEffect, useState } from "react";
import { fetchHealth, fetchVersion, type HealthResponse, type VersionResponse } from "../api";

export default function SystemePage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [version, setVersion] = useState<VersionResponse | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);

  const loadStatus = useCallback(async () => {
    setStatusError(null);
    try {
      const [h, v] = await Promise.all([fetchHealth(), fetchVersion()]);
      setHealth(h);
      setVersion(v);
    } catch (e) {
      setHealth(null);
      setVersion(null);
      setStatusError(e instanceof Error ? e.message : "Erreur inconnue");
    }
  }, []);

  useEffect(() => {
    void loadStatus();
  }, [loadStatus]);

  return (
    <section className="card">
      <div className="cardHead">
        <h2>Système</h2>
        <button type="button" className="btnSecondary" onClick={() => void loadStatus()}>
          Rafraîchir
        </button>
      </div>
      {statusError ? (
        <p className="error" role="alert">
          {statusError}
        </p>
      ) : (
        <dl className="kv">
          <dt>GET /health</dt>
          <dd>{health ? JSON.stringify(health) : "…"}</dd>
          <dt>GET /version</dt>
          <dd>{version ? JSON.stringify(version) : "…"}</dd>
        </dl>
      )}
    </section>
  );
}
