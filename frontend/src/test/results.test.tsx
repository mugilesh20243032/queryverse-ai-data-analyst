import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../shared";
import { FollowUpNote } from "../components/FollowUpNote";
import { Results } from "../components/Results";
import { api } from "../services/api";
import type { Analysis } from "../types/api";

const base: Analysis = {
  id: "a1", dataset: "retail", conversation_id: null, turn: 0, kind: "question", standalone_question: null, steps: [], checks: [], investigation: null,
  question: "Revenue by country", status: "completed", stage: null, tables_used: ["sales"],
  sql: "SELECT country, ROUND(SUM(line_total), 2) AS revenue_gbp FROM retail.sales GROUP BY country ORDER BY 2 DESC LIMIT 500",
  original_sql: "SELECT country, SUM(revenue) FROM sales GROUP BY country", assumptions: ["valid sales only"], explanation: "Revenue per country.",
  attempts: [{ stage: "draft", sql: "SELECT country, SUM(revenue) FROM sales", rule: "unknown_column", error: "Schema error: column revenue not found" },
             { stage: "repair 1", sql: "SELECT country, SUM(line_total) FROM sales" }],
  columns: ["country", "revenue_gbp"], column_types: ["text", "numeric"], rows: [["France", 51], ["Germany", 30.6]], row_count: 2,
  truncated: false, chart: { type: "bar", x: "country", y: ["revenue_gbp"], alternatives: ["bar", "hbar", "donut", "table"] }, summary: "France leads with 51 GBP.", key_findings: ["France first"],
  error: null, error_code: null, query_ms: 12, total_ms: 9000, model: "m", prompt_tokens: 10, completion_tokens: 5, trace_url: null,
  feedback_rating: null, feedback_comment: null, created_at: new Date().toISOString(),
};

function wrap(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<MemoryRouter><QueryClientProvider client={qc}><ToastProvider>{ui}</ToastProvider></QueryClientProvider></MemoryRouter>);
}

describe("Results", () => {
  it("shows the answer, the executed SQL, assumptions and the result table", () => {
    wrap(<Results a={base} />);
    expect(screen.getByText("France leads with 51 GBP.")).toBeInTheDocument();
    expect(screen.getByText(/validated · read-only/)).toBeInTheDocument();
    expect(screen.getByText("valid sales only")).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Query result" })).toHaveTextContent("Germany");
  });

  it("reveals earlier query attempts on demand", async () => {
    wrap(<Results a={base} />);
    const toggle = screen.getByRole("button", { name: /show 1 earlier attempt/i });
    await userEvent.setup().click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText(/column revenue not found/)).toBeInTheDocument();
  });

  it("explains a blocked request without showing results", () => {
    wrap(<Results a={{ ...base, status: "rejected_unsafe", sql: null, rows: [], summary: null, error: "This request was blocked: only read-only questions are allowed.",
      attempts: [{ stage: "draft", sql: "DROP TABLE retail.sales", rule: "not_read_only", error: "Only read-only SELECT queries are allowed (found DROP)." }] }} />);
    expect(screen.getAllByRole("alert")[0]).toHaveTextContent("Blocked before reaching the database");
    expect(screen.queryByRole("table", { name: "Query result" })).toBeNull();
  });

  it("asks for clarification when the question is out of scope", () => {
    wrap(<Results a={{ ...base, status: "needs_clarification", error: "Ask about the retail data." }} />);
    expect(screen.getByText("Not about this dataset")).toBeInTheDocument();
  });

  it("records feedback", async () => {
    const spy = vi.spyOn(api, "feedback").mockResolvedValue({ ...base, feedback_rating: 1 });
    wrap(<Results a={base} />);
    await userEvent.setup().click(screen.getByRole("button", { name: /yes/i }));
    await waitFor(() => expect(spy).toHaveBeenCalledWith("a1", 1, undefined));
  });

  it("shows a proven 'no data' answer with the database evidence and no chart", () => {
    wrap(<Results a={{ ...base, rows: [[null]], columns: ["revenue_gbp"], column_types: ["numeric"], row_count: 1,
      summary: "There is no matching data. Proven absent: 'Japan' does not occur anywhere in the data",
      investigation: { verdict: "confirmed_absent", summary: "Proven absent", suggestions: [], searched: ["sales.country", "countries.name"],
        probes: [{ label: "filter alone: country = 'Japan'", count: 0, note: "" }, { label: "look for 'Japan' in every text column", count: 0, note: "absent: 'Japan' does not occur anywhere in the data" }] } }} />);
    expect(screen.getByText(/confirmed by checking the database/)).toBeInTheDocument();
    expect(screen.getByText("proven: the data isn't there")).toBeInTheDocument();
    expect(screen.getByText(/Searched: sales.country, countries.name/)).toBeInTheDocument();
    expect(screen.queryByRole("radiogroup", { name: "Chart type" })).toBeNull();
  });

  it("keeps an accepted data-quality warning visible", () => {
    wrap(<Results a={{ ...base, checks: [{ code: "guest_customers", severity: "warning", message: "Guest buyers are grouped.", hint: "Add a filter." }] }} />);
    expect(screen.getByRole("note")).toHaveTextContent("Guest buyers are grouped.");
  });

  it("offers only the chart types that fit the result, and saves the choice", async () => {
    const spy = vi.spyOn(api, "setChart").mockResolvedValue({ ...base, chart: { ...base.chart!, type: "donut" } });
    wrap(<Results a={base} />);
    const group = screen.getByRole("radiogroup", { name: "Chart type" });
    expect(Array.from(group.querySelectorAll("button")).map((b) => b.textContent)).toEqual(["Bars", "Horizontal bars", "Donut", "Table only"]);
    await userEvent.setup().click(screen.getByRole("radio", { name: "Donut" }));
    expect(screen.getByRole("radio", { name: "Donut" })).toHaveAttribute("aria-checked", "true");
    await waitFor(() => expect(spy).toHaveBeenCalledWith("a1", "donut"));
  });
});

describe("chat memory", () => {
  it("says how a follow-up was read and which earlier answer it used", () => {
    render(<FollowUpNote a={{ ...base, kind: "follow_up", turn: 8, question: "by whom?",
      standalone_question: "Which customers purchased the track 'The Trooper'?", context_turns: [7] }} />);
    expect(screen.getByText(/understood as “Which customers purchased the track 'The Trooper'\?”/)).toBeInTheDocument();
    expect(screen.getByText("uses the answer to turn 7")).toBeInTheDocument();
  });

  it("shows nothing for a new question and names the source turn of a redrawn chart", () => {
    const { container } = render(<FollowUpNote a={base} />);
    expect(container).toBeEmptyDOMElement();
    render(<FollowUpNote a={{ ...base, kind: "revisualize", question: "as a pie", standalone_question: "as a pie", context_turns: [2] }} />);
    expect(screen.getByText("redrawn from turn 2")).toBeInTheDocument();
  });

  it("explains when the data doesn't hold the information asked for", () => {
    wrap(<Results a={{ ...base, status: "needs_clarification", error_code: "not_in_data",
      error: "Chinook has no likes or ratings; the closest measure is purchases." }} />);
    expect(screen.getByText("Not in the data")).toBeInTheDocument();
    expect(screen.getByText(/closest measure is purchases/)).toBeInTheDocument();
  });
});
