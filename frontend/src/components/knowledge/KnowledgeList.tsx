import { useCallback, useEffect, useState } from "react";
import {
  deleteKnowledge,
  fetchKnowledgeList,
  type KnowledgeItemSummary,
} from "../../api";
import { TAB_LABELS } from "../../knowledge/constants";

export default function KnowledgeList() {
  const [items, setItems] = useState<KnowledgeItemSummary[]>([]);
  const [loading, setLoading] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadList = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setItems(await fetchKnowledgeList());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erreur lors du chargement");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadList();
  }, [loadList]);

  async function onDelete(item: KnowledgeItemSummary) {
    const label = item.title || item.content_preview?.slice(0, 60) || "cette entrée";
    if (
      !window.confirm(
        `Supprimer « ${label} » ? Cette action est irréversible.`,
      )
    ) {
      return;
    }
    setDeletingId(item.id);
    setError(null);
    try {
      await deleteKnowledge(item.id);
      setItems((prev) => prev.filter((i) => i.id !== item.id));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erreur lors de la suppression");
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <>
      {error ? (
        <p className="error" role="alert">
          {error}
        </p>
      ) : null}
      <div className="cardHead knowledgeListHead">
        <h3>Entrées enregistrées</h3>
        <button type="button" className="btnSecondary" onClick={() => void loadList()} disabled={loading}>
          {loading ? "…" : "Rafraîchir"}
        </button>
      </div>
      {items.length === 0 ? (
        <p className="hint">Aucune connaissance enregistrée.</p>
      ) : (
        <ul className="knowledgeItems">
          {items.map((item) => (
            <li key={item.id} className="knowledgeItem">
              <div className="knowledgeItemHead">
                <span className="badge">{TAB_LABELS[item.source_type]}</span>
                <div className="knowledgeItemActions">
                  <time dateTime={item.created_at}>
                    {new Date(item.created_at).toLocaleString()}
                  </time>
                  <button
                    type="button"
                    className="btnDanger"
                    disabled={deletingId === item.id}
                    onClick={() => void onDelete(item)}
                  >
                    {deletingId === item.id ? "…" : "Supprimer"}
                  </button>
                </div>
              </div>
              <p className="knowledgeTitle">{item.title || "Sans titre"}</p>
              {item.source_uri ? <p className="knowledgeUri">{item.source_uri}</p> : null}
              {item.content_preview ? (
                <p className="knowledgePreview">{item.content_preview}</p>
              ) : null}
              <p className="knowledgeMeta">{item.chunk_count} chunk(s)</p>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
