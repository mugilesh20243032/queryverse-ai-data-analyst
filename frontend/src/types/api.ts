// Mirrors backend/app/schemas/api.py
export type AnalysisStatus = "queued" | "running" | "completed" | "needs_clarification" | "rejected_unsafe" | "failed" | "no_data";

export type ChartType = "metric" | "bar" | "hbar" | "line" | "area" | "donut" | "stacked_bar" | "grouped_bar" | "heatmap" | "scatter" | "histogram"
  | "treemap" | "pareto" | "combo" | "bubble" | "box" | "map" | "table";

export interface Chart {
  type: ChartType | "metrics" | "pie";      // "metrics"/"pie" only in answers saved before v2
  x?: string; y?: string[]; series?: string; alternatives?: ChartType[];
  value?: string; values?: string[]; requested_unavailable?: string;
  /** why this chart fits the data and question; size = bubble radius column; label = point labels; box = how to read box data */
  reason?: string; intent?: string; size?: string; label?: string; box?: "raw" | "quartiles";
  picked_by?: "agent" | "rules"; rule_choice?: ChartType;
}

export type AnswerType = "answer" | "why" | "vague" | "not_in_data" | "analysis" | "ask_user";

/** Computed in code from the result (shares, changes, ratios, incomplete periods): correct by construction. */
export interface Insight { kind: string; text: string; numbers: number[]; how: string; caveat: boolean }

/** One angle of a deep analysis: a separate validated read-only query with its own chart and insights. */
export interface Section {
  question: string; purpose: string; status: AnalysisStatus | "skipped"; sql: string | null; error?: string;
  columns?: string[]; types?: string[]; rows?: Cell[][]; row_count?: number; truncated?: boolean; chart?: Chart | null;
  summary?: string | null; key_findings?: string[]; insights?: Insight[]; checks?: Check[]; tables_used?: string[];
}
export interface Report {
  headline: string; headline_source: "model" | "computed";
  findings: { text: string; angle: number; source: "model" | "computed" }[];
  caveats: string[]; next_questions: string[]; dropped: string[];
}

export interface Attempt { stage: string; sql: string; rule?: string; error?: string }

export interface Probe { label: string; count: number | null; sql?: string | null; note: string }
export interface Diagnosis {
  verdict: "culprit_found" | "confirmed_absent" | "inconclusive";
  summary: string; probes: Probe[]; suggestions: string[]; searched: string[];
}

export type Cell = string | number | boolean | null;

export interface AgentStep {
  n: number; thought: string; action: string;
  args: { table?: string; column?: string; value?: string; sql?: string; message?: string };
  observation: string;
  status: "ok" | "failed" | "blocked" | "empty" | "warning" | "confirmed_absent" | "not_found" | "clarify" | string;
  data: { sql?: string | null; columns?: string[]; rows?: Cell[][]; row_count?: number; diagnosis?: Diagnosis; [k: string]: unknown };
  duration_ms?: number;
}

export interface Check { code: string; severity: "blocking" | "warning"; message: string; hint: string }

export interface Analysis {
  id: string; dataset: string; conversation_id: string | null; turn: number; kind: "question" | "follow_up" | "revisualize";
  question: string; standalone_question: string | null; context_turns?: number[]; status: AnalysisStatus; stage: string | null; tables_used: string[];
  sql: string | null; original_sql: string | null; assumptions: string[]; explanation: string | null; attempts: Attempt[];
  columns: string[]; column_types: string[]; rows: Cell[][]; row_count: number; truncated: boolean;
  chart: Chart | null; summary: string | null; key_findings: string[]; summary_source?: "model" | "computed" | null;
  steps: AgentStep[]; checks: Check[]; investigation: Diagnosis | null;
  error: string | null; error_code: string | null;
  answer_type?: AnswerType | null; notice?: string | null; suggestions?: string[];
  insights?: Insight[]; mode?: "question" | "analysis"; sections?: Section[]; report?: Report | null;
  query_ms: number | null; total_ms: number | null; model: string | null; prompt_tokens: number; completion_tokens: number;
  trace_url: string | null; feedback_rating: 1 | -1 | null; feedback_comment: string | null; created_at: string;
}

export interface AnalysisSummary {
  id: string; dataset: string; conversation_id: string | null; question: string; status: AnalysisStatus; row_count: number; total_ms: number | null;
  feedback_rating: 1 | -1 | null; created_at: string;
}
export interface Page<T> { items: T[]; total: number; limit: number; offset: number }

export interface Conversation { id: string; dataset: string; title: string; created_at: string; updated_at: string; turns: number; last_status: AnalysisStatus | null }
export interface ConversationDetail extends Conversation { messages: Analysis[] }

export interface Me { username: string; role: string; csrf_token: string | null }

export interface SchemaTable {
  name: string; kind: "table" | "view"; description: string | null; approx_rows: number;
  columns: { name: string; type: string; nullable: boolean; description: string | null }[]; references: string[];
  primary_key?: string[];
}

export interface TableRows {
  table: string; columns: string[]; types: string[]; rows: Cell[][]; total: number; limit: number; offset: number;
  order_by: string | null; filter: { column: string; value: string } | null;
}
export interface ValueSearch {
  value: string; found: boolean; match: string | null; searched: string[]; tried: string[];
  hits: { table: string; column: string; matches: [Cell, number][] }[];
}

export interface UserDataset {
  id: string; title: string; description: string; notes: string; examples: string[]; source_kind: string; files: string[];
  status: "importing" | "ready" | "failed"; progress: string | null; error: string | null; created_by: string | null; created_at: string;
  summary: { tables: Record<string, number>; primary_keys: Record<string, string[]>; foreign_keys: string[] } | null;
}

export interface DatasetSummary {
  id: string; title: string; description: string; license: string; source: string; period: string; currency: string;
  examples: string[]; tables: number; views: number; relationships: number; rows: number; default: boolean;
}

export interface DatasetInfo {
  id: string; title: string; description: string; examples: string[];
  name: string; source: string; license: string; citation: string; period: string; currency: string;
  tables: Record<string, number>;
  limits: { max_rows: number; query_timeout_ms: number; max_repairs: number; max_agent_steps: number; max_query_attempts: number; time_budget_s: number };
  quality_notes: string[]; workflow: { id: string; label: string }[]; models: { reasoning: string; sql: string };
}

/** One server-sent event of a running analysis (persisted rows; nothing is simulated). */
export interface AgentEvent {
  seq: number; type: "node" | "thought" | "step" | "status" | string; node?: string | null; status?: string | null; at?: string;
  phase?: "context" | "plan" | "explain"; step?: number | AgentStep | null; text?: string; action?: string;
  duration_ms?: number; summary?: string | null; error?: string | null;
}

export interface Health { ok: boolean; database: "ok" | "down"; dataset_loaded: boolean; tracing: boolean; models: { reasoning: string; sql: string } }
