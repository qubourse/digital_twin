import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  createMemoryEntry,
  deleteMemoryEntry,
  fetchMemoryList,
  type MemoryEntry,
  type MemoryKind,
} from "../api";

const KIND_OPTIONS: { value: MemoryKind; label: string }[] = [
  { value: "preference", label: "Préférence" },
  { value: "fact", label: "Fait" },
  { value: "instruction", label: "Instruction" },
];

const KIND_LABELS: Record<MemoryKind, string> = {
  preference: "Préférence",
  fact: "Fait",
  instruction: "Instruction",
};

export default function MemoirePage() {
  const [kind, setKind] = useState<MemoryKind>("preference");
  const [content, setContent] = useState("");
  const [items, setItems] = useState<MemoryEntry[]>([]);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const loadList = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setItems(await fetchMemoryList());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erreur lors du chargement");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadList();
  }, [loadList]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    setSubmitting(true);
    try {
      await createMemoryEntry(content, kind);
      setContent("");
      setSuccess("Entrée enregistrée — elle sera recherchée sémantiquement dans le chat.");
      await loadList();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur inconnue");
    } finally {
      setSubmitting(false);
    }
  }

  async function onDelete(entry: MemoryEntry) {
    const preview = entry.content.slice(0, 60);
    if (!window.confirm(`Supprimer « ${preview}… » ?`)) return;
    setDeletingId(entry.id);
    setError(null);
    try {
      await deleteMemoryEntry(entry.id);
      setItems((prev) => prev.filter((i) => i.id !== entry.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur lors de la suppression");
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <section className="card">
      <h2>Mémoire</h2>
      <p className="hint">
        Préférences, faits stables et consignes réutilisées à chaque conversation. Les entrées
        pertinentes sont injectées automatiquement dans le chat (recherche sémantique si clé API
        configurée).
      </p>

      <form className="form" onSubmit={(e) => void onSubmit(e)}>
        <label className="label" htmlFor="mem-kind">
          Type
        </label>
        <select
          id="mem-kind"
          className="input"
          value={kind}
          onChange={(e) => setKind(e.target.value as MemoryKind)}
        >
          {KIND_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>

        <label className="label" htmlFor="mem-content">
          Contenu
        </label>
        <textarea
          id="mem-content"
          className="input textarea"
          rows={5}
          value={content}
          onChange={(e) => setContent(e.target.value)}
          placeholder="Ex. Toujours répondre en français, tutoiement."
          required
        />

        <button type="submit" className="btnPrimary" disabled={submitting || !content.trim()}>
          {submitting ? "Enregistrement…" : "Ajouter à la mémoire"}
        </button>
      </form>

      {error ? (
        <p className="error" role="alert">
          {error}
        </p>
      ) : null}
      {success ? <p className="hint">{success}</p> : null}

      <MemoryEntryList
        items={items}
        loading={loading}
        deletingId={deletingId}
        onRefresh={loadList}
        onDelete={onDelete}
      />
    </section>
  );
}

function MemoryEntryList(props: {
  items: MemoryEntry[];
  loading: boolean;
  deletingId: string | null;
  onRefresh: () => void;
  onDelete: (entry: MemoryEntry) => void;
}) {
  const { items, loading, deletingId, onRefresh, onDelete } = props;
  return (
    <>
      <div className="cardHead knowledgeListHead">
        <h3>Entrées enregistrées</h3>
        <button type="button" className="btnSecondary" onClick={() => void onRefresh()} disabled={loading}>
          {loading ? "…" : "Rafraîchir"}
        </button>
      </div>
      {items.length === 0 ? (
        <p className="hint">Aucune entrée mémoire.</p>
      ) : (
        <ul className="knowledgeItems">
          {items.map((entry) => (
            <li key={entry.id} className="knowledgeItem">
              <div className="knowledgeItemHead">
                <span className="badge">{KIND_LABELS[entry.kind]}</span>
                <div className="knowledgeItemActions">
                  <time dateTime={entry.updated_at}>
                    {new Date(entry.updated_at).toLocaleString()}
                  </time>
                  <button
                    type="button"
                    className="btnDanger"
                    disabled={deletingId === entry.id}
                    onClick={() => onDelete(entry)}
                  >
                    {deletingId === entry.id ? "…" : "Supprimer"}
                  </button>
                </div>
              </div>
              <p className="knowledgePreview">{entry.content}</p>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
