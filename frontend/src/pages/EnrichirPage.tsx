import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  ingestKnowledgeConversation,
  ingestKnowledgeFile,
  ingestKnowledgeImage,
  ingestKnowledgeText,
  ingestKnowledgeUrl,
  type KnowledgeIngestResponse,
} from "../api";
import SourceTabs from "../components/knowledge/SourceTabs";
import { type SourceTab } from "../knowledge/constants";

export default function EnrichirPage() {
  const [tab, setTab] = useState<SourceTab>("text");
  const [title, setTitle] = useState("");
  const [textContent, setTextContent] = useState("");
  const [url, setUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [imagePrompt, setImagePrompt] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastResult, setLastResult] = useState<KnowledgeIngestResponse | null>(null);

  function onTabChange(next: SourceTab) {
    setTab(next);
    setError(null);
    setLastResult(null);
    setFile(null);
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLastResult(null);
    setSubmitting(true);
    const trimmedTitle = title.trim() || undefined;

    try {
      let result: KnowledgeIngestResponse;
      switch (tab) {
        case "text":
          result = await ingestKnowledgeText(textContent, trimmedTitle);
          break;
        case "conversation":
          result = await ingestKnowledgeConversation(textContent, trimmedTitle);
          break;
        case "file":
          if (!file) throw new Error("Sélectionnez un fichier.");
          result = await ingestKnowledgeFile(file, trimmedTitle);
          break;
        case "image":
          if (!file) throw new Error("Sélectionnez une image.");
          result = await ingestKnowledgeImage(file, {
            title: trimmedTitle,
            prompt: imagePrompt.trim() || undefined,
          });
          break;
        case "url":
          result = await ingestKnowledgeUrl(url, trimmedTitle);
          break;
      }
      setLastResult(result);
      setTextContent("");
      setUrl("");
      setFile(null);
      setImagePrompt("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur inconnue");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="card">
      <h2>Enrichir</h2>
      <p className="hint">
        Ajoutez des connaissances indexées en chunks en base PostgreSQL. Les images
        nécessitent une clé API compatible vision (OPENAI_API_KEY).
      </p>

      <SourceTabs tab={tab} onChange={onTabChange} />

      <form className="form" onSubmit={onSubmit}>
        <label className="label" htmlFor="k-title">
          Titre (optionnel)
        </label>
        <input
          id="k-title"
          className="input"
          type="text"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="Ex. Notes réunion produit"
        />

        {(tab === "text" || tab === "conversation") && (
          <>
            <label className="label" htmlFor="k-content">
              {tab === "text" ? "Texte" : "Conversation collée"}
            </label>
            <textarea
              id="k-content"
              className="textarea"
              rows={8}
              required
              value={textContent}
              onChange={(e) => setTextContent(e.target.value)}
              placeholder={
                tab === "conversation"
                  ? "User: …\nAssistant: …"
                  : "Saisissez ou collez votre texte…"
              }
            />
          </>
        )}

        {tab === "url" && (
          <>
            <label className="label" htmlFor="k-url">
              URL
            </label>
            <input
              id="k-url"
              className="input"
              type="url"
              required
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://…"
            />
          </>
        )}

        {(tab === "file" || tab === "image") && (
          <>
            <label className="label" htmlFor="k-file">
              {tab === "file" ? "Fichier" : "Image"}
            </label>
            <input
              id="k-file"
              className="input fileInput"
              type="file"
              required
              accept={
                tab === "image" ? "image/jpeg,image/png,image/gif,image/webp" : undefined
              }
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
            {tab === "file" ? <p className="hint">txt, md, csv, json, pdf, docx</p> : null}
          </>
        )}

        {tab === "image" && (
          <>
            <label className="label" htmlFor="k-prompt">
              Consigne vision (optionnel)
            </label>
            <input
              id="k-prompt"
              className="input"
              type="text"
              value={imagePrompt}
              onChange={(e) => setImagePrompt(e.target.value)}
              placeholder="Ex. Extraire le texte du tableau"
            />
          </>
        )}

        <button type="submit" className="btnPrimary" disabled={submitting}>
          {submitting ? "Ajout…" : "Ajouter à la base"}
        </button>
      </form>

      {error ? (
        <p className="error" role="alert">
          {error}
        </p>
      ) : null}

      {lastResult ? (
        <div className="reply">
          <p className="replyMeta">
            Ajouté — <strong>{lastResult.chunk_count}</strong> chunk(s).{" "}
            <Link to="/consulter" className="inlineLink">
              Voir dans Consulter
            </Link>
          </p>
          <pre className="replyBody">{lastResult.content_preview}</pre>
        </div>
      ) : null}
    </section>
  );
}
