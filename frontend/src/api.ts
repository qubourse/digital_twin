export function getApiBaseUrl(): string {
  const raw = import.meta.env.VITE_API_BASE_URL;
  if (raw === undefined || raw === "") {
    return "";
  }
  return raw.replace(/\/$/, "");
}

function htmlInsteadOfJsonHint(): string {
  return (
    "Réponse HTML au lieu de JSON. En dev Docker, laissez VITE_API_BASE_URL vide " +
    "(proxy Vite → API). Sinon définissez VITE_API_BASE_URL=http://localhost:8000."
  );
}

async function parseApiError(r: Response): Promise<string> {
  const text = await r.text();
  if (!text) return `Erreur ${r.status}`;
  if (text.trimStart().startsWith("<!")) return htmlInsteadOfJsonHint();
  try {
    const data = JSON.parse(text) as { detail?: string | { msg?: string }[] };
    if (typeof data.detail === "string") return data.detail;
    if (Array.isArray(data.detail)) {
      return data.detail.map((d) => d.msg ?? JSON.stringify(d)).join("; ");
    }
  } catch {
    /* pas du JSON */
  }
  return text;
}

async function parseJsonResponse<T>(r: Response): Promise<T> {
  const contentType = r.headers.get("content-type") ?? "";
  if (!contentType.includes("application/json")) {
    const text = await r.text();
    if (text.trimStart().startsWith("<!")) {
      throw new Error(htmlInsteadOfJsonHint());
    }
    throw new Error(text.slice(0, 300) || `Erreur ${r.status}`);
  }
  return r.json() as Promise<T>;
}

export type HealthResponse = { status: string; db?: string };
export type VersionResponse = { version: string; name: string };
export type ChatResponse = {
  reply: string;
  mode: string;
  conversation_id: string;
  knowledge_chunks_used: number;
  memory_entries_used?: number;
  history_messages_used?: number;
};

export type MemoryKind = "preference" | "fact" | "instruction";

export type MemoryEntry = {
  id: string;
  kind: MemoryKind;
  content: string;
  created_at: string;
  updated_at: string;
};

export type KnowledgeSourceType =
  | "text"
  | "conversation"
  | "file"
  | "image"
  | "url";

export type KnowledgeIngestResponse = {
  id: string;
  source_type: KnowledgeSourceType;
  title: string | null;
  source_uri: string | null;
  chunk_count: number;
  content_preview: string;
};

export type KnowledgeItemSummary = {
  id: string;
  source_type: KnowledgeSourceType;
  title: string | null;
  source_uri: string | null;
  content_preview: string | null;
  chunk_count: number;
  created_at: string;
};

export async function fetchHealth(): Promise<HealthResponse> {
  const r = await fetch(`${getApiBaseUrl()}/health`);
  if (!r.ok) {
    throw new Error(`Health: ${r.status}`);
  }
  return r.json() as Promise<HealthResponse>;
}

export async function fetchVersion(): Promise<VersionResponse> {
  const r = await fetch(`${getApiBaseUrl()}/version`);
  if (!r.ok) {
    throw new Error(`Version: ${r.status}`);
  }
  return r.json() as Promise<VersionResponse>;
}

export async function sendChat(
  message: string,
  options?: {
    model?: string;
    conversationId?: string | null;
  },
): Promise<ChatResponse> {
  const body: Record<string, unknown> = {
    message,
    model: options?.model?.trim() ? options.model.trim() : null,
  };
  if (options?.conversationId) {
    body.conversation_id = options.conversationId;
  }
  const r = await fetch(`${getApiBaseUrl()}/v1/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) {
    const text = await r.text();
    throw new Error(text || `Chat: ${r.status}`);
  }
  return r.json() as Promise<ChatResponse>;
}

export async function ingestKnowledgeText(
  content: string,
  title?: string,
): Promise<KnowledgeIngestResponse> {
  const r = await fetch(`${getApiBaseUrl()}/v1/knowledge/text`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ content, title: title ?? null }),
  });
  if (!r.ok) throw new Error(await parseApiError(r));
  return r.json() as Promise<KnowledgeIngestResponse>;
}

export async function ingestKnowledgeConversation(
  content: string,
  title?: string,
): Promise<KnowledgeIngestResponse> {
  const r = await fetch(`${getApiBaseUrl()}/v1/knowledge/conversation`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ content, title: title ?? null }),
  });
  if (!r.ok) throw new Error(await parseApiError(r));
  return r.json() as Promise<KnowledgeIngestResponse>;
}

export async function ingestKnowledgeUrl(
  url: string,
  title?: string,
): Promise<KnowledgeIngestResponse> {
  const r = await fetch(`${getApiBaseUrl()}/v1/knowledge/url`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url, title: title ?? null }),
  });
  if (!r.ok) throw new Error(await parseApiError(r));
  return r.json() as Promise<KnowledgeIngestResponse>;
}

export async function ingestKnowledgeFile(
  file: File,
  title?: string,
): Promise<KnowledgeIngestResponse> {
  const form = new FormData();
  form.append("file", file);
  if (title) form.append("title", title);
  const r = await fetch(`${getApiBaseUrl()}/v1/knowledge/file`, {
    method: "POST",
    body: form,
  });
  if (!r.ok) throw new Error(await parseApiError(r));
  return r.json() as Promise<KnowledgeIngestResponse>;
}

export async function ingestKnowledgeImage(
  file: File,
  options?: { title?: string; prompt?: string },
): Promise<KnowledgeIngestResponse> {
  const form = new FormData();
  form.append("file", file);
  if (options?.title) form.append("title", options.title);
  if (options?.prompt) form.append("prompt", options.prompt);
  const r = await fetch(`${getApiBaseUrl()}/v1/knowledge/image`, {
    method: "POST",
    body: form,
  });
  if (!r.ok) throw new Error(await parseApiError(r));
  return r.json() as Promise<KnowledgeIngestResponse>;
}

export async function fetchKnowledgeList(): Promise<KnowledgeItemSummary[]> {
  const r = await fetch(`${getApiBaseUrl()}/v1/knowledge`);
  if (!r.ok) throw new Error(await parseApiError(r));
  return r.json() as Promise<KnowledgeItemSummary[]>;
}

export async function deleteKnowledge(id: string): Promise<void> {
  const r = await fetch(`${getApiBaseUrl()}/v1/knowledge/${id}`, {
    method: "DELETE",
  });
  if (r.status === 404) {
    throw new Error("Connaissance introuvable.");
  }
  if (!r.ok) throw new Error(await parseApiError(r));
}

export async function fetchMemoryList(): Promise<MemoryEntry[]> {
  const r = await fetch(`${getApiBaseUrl()}/v1/memory`);
  if (!r.ok) throw new Error(await parseApiError(r));
  return r.json() as Promise<MemoryEntry[]>;
}

export async function createMemoryEntry(
  content: string,
  kind: MemoryKind = "fact",
): Promise<MemoryEntry> {
  const r = await fetch(`${getApiBaseUrl()}/v1/memory`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ content, kind }),
  });
  if (!r.ok) throw new Error(await parseApiError(r));
  return r.json() as Promise<MemoryEntry>;
}

export async function deleteMemoryEntry(id: string): Promise<void> {
  const r = await fetch(`${getApiBaseUrl()}/v1/memory/${id}`, { method: "DELETE" });
  if (r.status === 404) {
    throw new Error("Entrée mémoire introuvable.");
  }
  if (!r.ok) throw new Error(await parseApiError(r));
}

export type UsageOperationBreakdown = {
  operation: string;
  cost_usd: number;
  tokens: number;
  count: number;
};

export type UsageSummaryResponse = {
  total_cost_usd: number;
  total_tokens: number;
  request_count: number;
  avg_duration_ms: number;
  by_operation: UsageOperationBreakdown[];
  from: string;
  to: string;
};

export type DailyUsagePoint = {
  date: string;
  cost_usd: number;
  tokens: number;
  count: number;
};

export type UsageEventItem = {
  id: string;
  operation: string;
  model: string;
  total_tokens: number;
  cost_usd: number;
  duration_ms: number;
  created_at: string;
};

export type UsageEventsListResponse = {
  items: UsageEventItem[];
  total: number;
  limit: number;
  offset: number;
};

function usageQueryParams(range: { from: string; to: string }): string {
  return new URLSearchParams({ from: range.from, to: range.to }).toString();
}

export async function fetchUsageSummary(range: {
  from: string;
  to: string;
}): Promise<UsageSummaryResponse> {
  const r = await fetch(
    `${getApiBaseUrl()}/v1/usage/summary?${usageQueryParams(range)}`,
  );
  if (!r.ok) throw new Error(await parseApiError(r));
  return parseJsonResponse<UsageSummaryResponse>(r);
}

export async function fetchUsageDaily(range: {
  from: string;
  to: string;
}): Promise<DailyUsagePoint[]> {
  const r = await fetch(
    `${getApiBaseUrl()}/v1/usage/daily?${usageQueryParams(range)}`,
  );
  if (!r.ok) throw new Error(await parseApiError(r));
  return parseJsonResponse<DailyUsagePoint[]>(r);
}

export async function fetchUsageEvents(
  range: { from: string; to: string },
  options?: { limit?: number; offset?: number },
): Promise<UsageEventsListResponse> {
  const params = new URLSearchParams(usageQueryParams(range));
  if (options?.limit != null) params.set("limit", String(options.limit));
  if (options?.offset != null) params.set("offset", String(options.offset));
  const r = await fetch(`${getApiBaseUrl()}/v1/usage/events?${params}`);
  if (!r.ok) throw new Error(await parseApiError(r));
  return parseJsonResponse<UsageEventsListResponse>(r);
}
