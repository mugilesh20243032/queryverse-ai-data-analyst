import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { ToastProvider } from "../shared";
import { AnalysisProgress, reportMarkdown } from "../components/Report";
import { Results } from "../components/Results";
import { verdictOf } from "../components/Verdict";
import type { AgentEvent, Analysis } from "../types/api";

const base: Analysis = {
  id: "a1", dataset: "retail", conversation_id: "c1", turn: 1, kind: "question", standalone_question: null, steps: [], checks: [], investigation: null,
  question: "Revenue by country", status: "completed", stage: null, tables_used: ["sales"], sql: "SELECT 1", original_sql: null,
  assumptions: [], explanation: "x", attempts: [], columns: ["country", "revenue"], column_types: ["text", "numeric"],
  rows: [["UK", 80], ["DE", 20]], row_count: 2, truncated: false, chart: { type: "bar", x: "country", y: ["revenue"], alternatives: ["bar", "table"] },
  summary: "UK leads.", key_findings: [], error: null, error_code: null, query_ms: 1, total_ms: 1, model: "m", prompt_tokens: 0, completion_tokens: 0,
  trace_url: null, feedback_rating: null, feedback_comment: null, created_at: new Date().toISOString(),
};

function wrap(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<MemoryRouter><QueryClientProvider client={qc}><ToastProvider>{ui}</ToastProvider></QueryClientProvider></MemoryRouter>);
}

const analysis: Analysis = {
  ...base, question: "Analyse our revenue", mode: "analysis", answer_type: "analysis", summary: "France leads with 51.",
  sections: [
    { question: "Revenue by country", purpose: "breakdown", status: "completed", sql: "SELECT country ...", columns: ["country", "revenue"], types: ["text", "numeric"],
      rows: [["France", 51], ["UK", 49.65]], row_count: 2, chart: { type: "bar", x: "country", y: ["revenue"], alternatives: ["bar", "table"] },
      summary: "France leads.", insights: [{ kind: "leader_share", text: "France accounts for 50.7% of the total revenue.", numbers: [50.7], how: "France ÷ total", caveat: false }] },
    { question: "Revenue by product", purpose: "", status: "rejected_unsafe", sql: null, error: "Blocked." },
  ],
  report: { headline: "France leads with 51.", headline_source: "model", findings: [{ text: "France has 51 in revenue.", angle: 1, source: "model" }],
    caveats: ["1 of 2 angles returned no confirmed result: Revenue by product."], next_questions: ["Which products sell best in France?"], dropped: ["Revenue rose 300%."] },
  suggestions: ["Which products sell best in France?"],
};

describe("computed insights", () => {
  it("lists them with how each was calculated, and marks caveats", () => {
    wrap(<Results a={{ ...base, insights: [
      { kind: "leader_share", text: "UK accounts for 80.0% of the total revenue.", numbers: [80], how: "UK ÷ the total revenue", caveat: false },
      { kind: "partial_period", text: "December 2011 is incomplete.", numbers: [], how: "last date vs end of month", caveat: true }] }} />);
    const list = screen.getByTestId("insights");
    expect(within(list).getByText("UK accounts for 80.0% of the total revenue.").closest("li")).toHaveAttribute("title", "How: UK ÷ the total revenue");
    expect(within(list).getAllByText("computed")).toHaveLength(2);
  });
});

describe("deep analysis", () => {
  it("shows the headline, findings that point at their angle, caveats and every angle", () => {
    wrap(<Results a={analysis} />);
    const rep = screen.getByTestId("analysis-report");
    expect(within(rep).getByText("France leads with 51.")).toBeInTheDocument();
    expect(within(rep).getByRole("button", { name: "angle 1" })).toHaveAttribute("title", "Evidence: angle 1");
    expect(within(rep).getByRole("note")).toHaveTextContent("1 of 2 angles returned no confirmed result");
    expect(within(rep).getByText(/1 unsupported finding was left out/)).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Angle 1: Revenue by country" })).toHaveTextContent("France accounts for 50.7%");
    expect(screen.getByRole("region", { name: "Angle 2: Revenue by product" })).toHaveTextContent("No confirmed result: Blocked.");
    expect(screen.getByRole("button", { name: "Which products sell best in France?" })).toBeInTheDocument();
    expect(verdictOf(analysis)?.label).toBe("Analysis: 1 angle");
  });

  it("exports the report as Markdown with its evidence", () => {
    const md = reportMarkdown(analysis);
    expect(md).toContain("# Analyse our revenue");
    expect(md).toContain("- France has 51 in revenue. _(angle 1)_");
    expect(md).toContain("### 1. Revenue by country");
    expect(md).toContain("```sql\nSELECT country ...\n```");
  });

  it("shows live progress per angle from the server's events", () => {
    const ev = (e: Partial<AgentEvent> & Record<string, unknown>) => ({ seq: 0, type: "node", ...e }) as AgentEvent;
    render(<AnalysisProgress stage="angle 2/3" nodes={[
      ev({ node: "plan_analysis", status: "completed", angles: ["Revenue by month", "Revenue by country", "Top customers"] }),
      ev({ node: "angle", status: "running", angle: 1 }), ev({ node: "angle", status: "completed", angle: 1 }),
      ev({ node: "angle", status: "running", angle: 2 })]} />);
    const p = screen.getByTestId("analysis-progress");
    expect(p).toHaveTextContent("Deep analysis: 3 angles");
    expect(within(p).getAllByRole("listitem").map((li) => li.textContent)).toEqual(["1. Revenue by month", "2. Revenue by country", "3. Top customers"]);
  });
});
