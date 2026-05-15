import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { sendChat } from "../api";

type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  meta?: {
    mode: string;
    knowledgeChunksUsed: number;
    memoryEntriesUsed: number;
    historyMessagesUsed: number;
  };
};

const MODEL_OPTIONS: { value: string; label: string }[] = [
  { value: "", label: "Défaut (serveur)" },
  { value: "gpt-4o-mini", label: "gpt-4o-mini" },
  { value: "gpt-4o", label: "gpt-4o" },
  { value: "gpt-4.1-mini", label: "gpt-4.1-mini" },
];

function nextId(): string {
  return crypto.randomUUID();
}

export default function DiscuterPage() {
  const [message, setMessage] = useState("");
  const [model, setModel] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [chatError, setChatError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const historyEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    historyEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  async function submitMessage() {
    const text = message.trim();
    if (!text || sending) return;

    setChatError(null);
    const userMsg: ChatMessage = { id: nextId(), role: "user", content: text };
    setMessages((prev) => [...prev, userMsg]);
    setMessage("");
    setSending(true);

    try {
      const res = await sendChat(text, {
        model: model.trim() || undefined,
        conversationId,
      });
      setMessages((prev) => [
        ...prev,
        {
          id: nextId(),
          role: "assistant",
          content: res.reply,
          meta: {
            mode: res.mode,
            knowledgeChunksUsed: res.knowledge_chunks_used,
            memoryEntriesUsed: res.memory_entries_used ?? 0,
            historyMessagesUsed: res.history_messages_used ?? 0,
          },
        },
      ]);
      setConversationId(res.conversation_id);
    } catch (err) {
      setChatError(err instanceof Error ? err.message : "Erreur inconnue");
    } finally {
      setSending(false);
    }
  }

  function onSend(e: FormEvent) {
    e.preventDefault();
    void submitMessage();
  }

  function onMessageKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void submitMessage();
    }
  }

  function startNewConversation() {
    setConversationId(null);
    setMessages([]);
    setChatError(null);
    setMessage("");
  }

  return (
    <section className="card cardChat" aria-busy={sending}>
      <h2>Discuter</h2>
      <p className="hint">
        POST /v1/chat — l’historique de la conversation (questions / réponses précédentes) est
        transmis au modèle tant que vous restez dans la même conversation. La mémoire long terme
        et les extraits knowledge pertinents sont aussi injectés. Sans clé API, réponse en mode stub.
      </p>
      {conversationId ? (
        <p className="hint">
          Conversation : <code>{conversationId}</code>{" "}
          <button type="button" className="btnSecondary" onClick={startNewConversation}>
            Nouvelle conversation
          </button>
        </p>
      ) : null}

      {messages.length > 0 ? (
        <div className="chatHistory" role="log" aria-live="polite" aria-relevant="additions">
          <h3 className="chatHistoryTitle">Historique</h3>
          <ul className="chatMessages">
            {messages.map((msg) => (
              <li key={msg.id} className={`chatMessage chatMessage--${msg.role}`}>
                <span className="chatMessageRole">
                  {msg.role === "user" ? "Vous" : "Assistant"}
                </span>
                {msg.meta ? (
                  <p className="chatMessageMeta">
                    Mode : <strong>{msg.meta.mode}</strong>
                    {msg.meta.memoryEntriesUsed > 0 ? (
                      <>
                        {" "}
                        — mémoire : <strong>{msg.meta.memoryEntriesUsed}</strong>
                      </>
                    ) : null}
                    {msg.meta.knowledgeChunksUsed > 0 ? (
                      <>
                        {" "}
                        — chunks knowledge : <strong>{msg.meta.knowledgeChunksUsed}</strong>
                      </>
                    ) : null}
                    {msg.meta.historyMessagesUsed > 1 ? (
                      <>
                        {" "}
                        — historique : <strong>{msg.meta.historyMessagesUsed}</strong> messages
                      </>
                    ) : null}
                  </p>
                ) : null}
                <pre className="chatMessageBody">{msg.content}</pre>
              </li>
            ))}
          </ul>
          <div ref={historyEndRef} className="chatHistoryAnchor" aria-hidden />
        </div>
      ) : null}

      {sending ? (
        <div className="chatLoading" role="status" aria-live="polite" aria-atomic="true">
          <div className="chatLoadingRow">
            <span className="chatLoadingSpinner" aria-hidden />
            <div className="chatLoadingText">
              <p className="chatLoadingTitle">Réponse en cours de génération</p>
              <p className="chatLoadingHint">
                Recherche dans la knowledge base et appel au modèle…
              </p>
            </div>
          </div>
          <div className="chatLoadingBar" aria-hidden />
        </div>
      ) : null}

      {chatError ? (
        <p className="error" role="alert">
          {chatError}
        </p>
      ) : null}

      <form className="form chatForm" onSubmit={onSend}>
        <label className="label" htmlFor="model">
          Modèle
        </label>
        <select
          id="model"
          className="input"
          value={model}
          onChange={(e) => setModel(e.target.value)}
          disabled={sending}
        >
          {MODEL_OPTIONS.map((opt) => (
            <option key={opt.value || "default"} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>

        <label className="label" htmlFor="msg">
          Message
        </label>
        <textarea
          id="msg"
          className="textarea"
          rows={3}
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          onKeyDown={onMessageKeyDown}
          placeholder="Écrivez votre message… (Entrée pour envoyer, Maj+Entrée pour un saut de ligne)"
          required
          minLength={1}
          disabled={sending}
        />
        <p className="hint chatFormHint">Entrée pour envoyer · Maj+Entrée pour un saut de ligne</p>
        <button type="submit" className="btnPrimary" disabled={sending || !message.trim()}>
          {sending ? "Envoi en cours…" : "Envoyer"}
        </button>
      </form>
    </section>
  );
}
