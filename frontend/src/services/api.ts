import { ApiError, createApiClient } from "../shared";
import type { DatasetSummary, UserDataset, TableRows, ValueSearch, Health, Analysis, AnalysisSummary, Conversation, ConversationDetail, DatasetInfo, Me, Page, SchemaTable } from "../types/api";

// The session lives in an httpOnly cookie the page can't read. The CSRF token (returned by login and /auth/me) is kept
// in memory only and sent on every write. No API key ever reaches the browser.
let csrf: string | null = null;
export const setCsrf = (t: string | null) => { csrf = t; };

const unauthorized = new Set<() => void>();
/** Subscribe to "the session ended" (any 401 except a failed login). Returns the unsubscribe function. */
export function onUnauthorized(fn: () => void): () => void {
  unauthorized.add(fn);
  return () => { unauthorized.delete(fn); };
}

const http = createApiClient("/api/v1", { timeoutMs: 20_000, headers: (): Record<string, string> => (csrf ? { "X-CSRF-Token": csrf } : {}) });

async function call<T>(p: Promise<T>, notify = true): Promise<T> {
  try {
    return await p;
  } catch (e) {
    if (notify && e instanceof ApiError && e.status === 401) unauthorized.forEach((f) => f());
    throw e;
  }
}

export interface HistoryQuery { status?: string; q?: string; since?: string; until?: string; limit?: number; offset?: number; dataset?: string }

export const api = {
  // auth
  login: (username: string, password: string) => call(http.post<Me>("/auth/login", { username, password }), false),
  logout: () => call(http.post<void>("/auth/logout"), false),
  me: () => call(http.get<Me>("/auth/me"), false),
  health: () => call(http.get<Health>("/health"), false),
  // analyses
  ask: (question: string, dataset?: string) => call(http.post<{ id: string }>("/analytics/questions", { question, dataset })),
  analysis: (id: string) => call(http.get<Analysis>(`/analytics/questions/${id}`)),
  eventsUrl: (id: string) => http.url(`/analytics/questions/${id}/events`),
  feedback: (id: string, rating: 1 | -1, comment?: string) => call(http.post<Analysis>(`/analytics/questions/${id}/feedback`, { rating, comment })),
  setChart: (id: string, type: string) => call(http.request<Analysis>(`/analytics/questions/${id}/chart`, { method: "PUT", body: { type } })),
  history: (q: HistoryQuery) => call(http.get<Page<AnalysisSummary>>("/analytics/history", { ...q })),
  datasets: () => call(http.get<DatasetSummary[]>("/analytics/datasets")),
  uploads: () => call(http.get<UserDataset[]>("/datasets/uploads")),
  upload: (id: string) => call(http.get<UserDataset>(`/datasets/uploads/${id}`)),
  deleteDataset: (id: string) => call(http.del<void>(`/datasets/${id}`)),
  /** multipart upload (the JSON client can't send files); same cookie session + CSRF header */
  uploadDataset: async (form: FormData): Promise<UserDataset> => {
    const r = await fetch("/api/v1/datasets/upload", { method: "POST", body: form, headers: csrf ? { "X-CSRF-Token": csrf } : {} });
    const data = await r.json().catch(() => null);
    if (!r.ok) {
      if (r.status === 401) unauthorized.forEach((f) => f());
      throw new ApiError(r.status, data?.error?.code ?? "http_error", data?.error?.message ?? (r.status === 413 ? "The files are too large (limit 200 MB)." : `Upload failed (${r.status}).`));
    }
    return data as UserDataset;
  },
  schema: (dataset?: string) => call(http.get<SchemaTable[]>("/analytics/schema", { dataset })),
  tableRows: (name: string, q: { limit?: number; offset?: number; order_by?: string; desc?: boolean; filter_column?: string; filter_value?: string; dataset?: string }) =>
    call(http.get<TableRows>(`/analytics/tables/${encodeURIComponent(name)}/rows`, { ...q })),
  search: (value: string, table?: string, column?: string, dataset?: string) => call(http.get<ValueSearch>("/analytics/search", { value, table, column, dataset })),
  dataset: (dataset?: string) => call(http.get<DatasetInfo>("/analytics/dataset", { dataset })),
  // chat
  conversations: (q?: string) => call(http.get<Page<Conversation>>("/conversations", { q, limit: 100 })),
  conversation: (id: string) => call(http.get<ConversationDetail>(`/conversations/${id}`)),
  createConversation: (title?: string, dataset?: string) => call(http.post<Conversation>("/conversations", { ...(title ? { title } : {}), ...(dataset ? { dataset } : {}) })),
  renameConversation: (id: string, title: string) => call(http.patch<Conversation>(`/conversations/${id}`, { title })),
  deleteConversation: (id: string) => call(http.del<void>(`/conversations/${id}`)),
  send: (cid: string, question: string, mode?: "question" | "analysis") =>
    call(http.post<{ id: string }>(`/conversations/${cid}/messages`, { question, ...(mode ? { mode } : {}) })),
};
