import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../shared";
import { ChartView } from "../components/Chart";
import { Results } from "../components/Results";
import { verdictOf } from "../components/Verdict";
import { boxStats, countryName, paretoData, toRecords } from "../lib/chartData";
import { api } from "../services/api";
import type { Analysis } from "../types/api";

const base: Analysis = {
  id: "a1", dataset: "retail", conversation_id: "c1", turn: 1, kind: "question", standalone_question: null, steps: [], checks: [], investigation: null,
  question: "Revenue by country", status: "completed", stage: null, tables_used: ["sales"], sql: "SELECT 1", original_sql: null,
  assumptions: [], explanation: "x", attempts: [],
  columns: ["country", "revenue"], column_types: ["text", "numeric"],
  rows: [["United Kingdom", 900], ["EIRE", 60], ["Germany", 40], ["France", 30], ["European Community", 5]], row_count: 5, truncated: false,
  chart: { type: "bar", x: "country", y: ["revenue"], alternatives: ["bar", "hbar", "map", "treemap", "pareto", "donut", "table"], reason: "Bars: compare values across categories." },
  summary: "UK leads.", key_findings: [], error: null, error_code: null, query_ms: 1, total_ms: 1, model: "m", prompt_tokens: 0, completion_tokens: 0,
  trace_url: null, feedback_rating: null, feedback_comment: null, created_at: new Date().toISOString(),
};

function wrap(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<MemoryRouter><QueryClientProvider client={qc}><ToastProvider>{ui}</ToastProvider></QueryClientProvider></MemoryRouter>);
}

describe("chart data helpers", () => {
  it("pareto sorts descending and accumulates to 100%", () => {
    const rows = paretoData(toRecords(["p", "v"], [["a", 10], ["b", 60], ["c", 30]]), "p", "v");
    expect(rows.map((r) => r.p)).toEqual(["b", "c", "a"]);
    expect(rows.map((r) => r.cumulative_pct)).toEqual([60, 90, 100]);
  });

  it("box stats from raw values per group, and from quartile columns", () => {
    const raw = boxStats(toRecords(["g", "v"], [["a", 1], ["a", 2], ["a", 3], ["a", 4], ["a", 5], ["b", 10], ["b", 20]]), "g", ["v"], "raw");
    expect(raw[0]).toMatchObject({ group: "b", min: 10, median: 15, max: 20, n: 2 });
    expect(raw[1]).toMatchObject({ group: "a", min: 1, q1: 2, median: 3, q3: 4, max: 5 });
    const q = boxStats(toRecords(["genre", "min_ms", "q1_ms", "median_ms", "q3_ms", "max_ms"], [["Rock", 1, 2, 3, 4, 9]]), "genre",
      ["min_ms", "q1_ms", "median_ms", "q3_ms", "max_ms"], "quartiles");
    expect(q).toEqual([{ group: "Rock", min: 1, q1: 2, median: 3, q3: 4, max: 9, n: 0 }]);
  });

  it("maps dataset country spellings to map names and refuses to guess the rest", () => {
    const known = new Set(["United States of America", "Ireland", "United Kingdom", "South Africa", "Germany"]);
    expect(countryName("USA", known)).toBe("United States of America");
    expect(countryName("EIRE", known)).toBe("Ireland");
    expect(countryName("RSA", known)).toBe("South Africa");
    expect(countryName("germany", known)).toBe("Germany");
    expect(countryName("European Community", known)).toBeNull();
    expect(countryName("Unspecified", known)).toBeNull();
  });
});

describe("chart view", () => {
  it("explains why the chart was chosen and offers only the valid types, each with a hint", () => {
    wrap(<ChartView a={base} persist={false} />);
    expect(screen.getByTestId("chart-reason")).toHaveTextContent("Bars: compare values across categories.");
    const group = screen.getByRole("radiogroup", { name: "Chart type" });
    expect(within(group).getAllByRole("radio").map((b) => b.textContent)).toEqual(["Bars", "Horizontal bars", "Map", "Treemap", "Pareto", "Donut", "Table only"]);
    expect(screen.getByRole("radio", { name: "Pareto" })).toHaveAttribute("title", expect.stringMatching(/concentrated/));
  });

  it("marks a chart picked by the chart agent and says what the rules would have chosen", () => {
    wrap(<ChartView a={{ ...base, chart: { ...base.chart!, type: "treemap", picked_by: "agent", rule_choice: "bar", reason: "Treemap: shares of many parts." } }} persist={false} />);
    const badge = screen.getByText("chart agent");
    expect(badge).toHaveAttribute("title", "The rules suggested Bars");
    expect(document.querySelector("[data-chart-type='treemap']")).not.toBeNull();
  });

  it("switching type updates the explanation", async () => {
    wrap(<ChartView a={base} persist={false} />);
    await userEvent.setup().click(screen.getByRole("radio", { name: "Pareto" }));
    expect(screen.getByTestId("chart-reason")).toHaveTextContent(/Pareto: how concentrated/);
    expect(document.querySelector("[data-chart-type='pareto']")).not.toBeNull();
  });

  it("'Table only' shows the table where the page has none below the chart, and points below where it does", () => {
    const a = { ...base, chart: { ...base.chart!, type: "table" as const } };
    const { unmount } = wrap(<ChartView a={a} persist={false} table={<p>the grid</p>} />);
    expect(screen.getByTestId("chart-table")).toHaveTextContent("the grid");
    expect(screen.queryByText(/in the table below/)).toBeNull();
    unmount();
    wrap(<ChartView a={a} persist={false} />);
    expect(screen.getByText(/full result is in the table below/)).toBeInTheDocument();
  });

  it("draws a world map and lists places that aren't countries on it", async () => {
    wrap(<ChartView a={{ ...base, chart: { ...base.chart!, type: "map" } }} persist={false} />);
    expect(await screen.findByRole("img", { name: /revenue by country on a world map/i })).toBeInTheDocument();
    expect(await screen.findByTestId("map-missing")).toHaveTextContent("European Community");
    expect(screen.getByTestId("map-missing")).not.toHaveTextContent("EIRE");
  });

  it("draws a box plot per group from raw values", () => {
    const rows = ["Rock", "Jazz"].flatMap((g, k) => Array.from({ length: 12 }, (_, i) => [g, (i + 1) * (k + 1)]));
    wrap(<ChartView a={{ ...base, columns: ["genre", "seconds"], rows, row_count: rows.length,
      chart: { type: "box", x: "genre", y: ["seconds"], box: "raw", alternatives: ["box", "table"], reason: "Box plot: spread per group." } }} persist={false} />);
    const items = screen.getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(items[0]).toHaveAttribute("aria-label", "Jazz: min 2, median 13, max 24");
  });
});

describe("answer verdicts", () => {
  it("labels each kind of answer", () => {
    expect(verdictOf(base)?.label).toBe("Answered");
    expect(verdictOf({ ...base, assumptions: ["valid sales only"] })?.label).toBe("Answered with assumptions");
    expect(verdictOf({ ...base, answer_type: "why" })?.label).toBe("Why: measurable factors only");
    expect(verdictOf({ ...base, status: "needs_clarification", error_code: "vague", answer_type: "vague" })?.label).toBe("Too vague: pick one");
    expect(verdictOf({ ...base, status: "needs_clarification", error_code: "not_in_data" })?.label).toBe("Not in the data");
    expect(verdictOf({ ...base, status: "running" })).toBeNull();
  });

  it("shows the why notice with the answer", () => {
    wrap(<Results a={{ ...base, answer_type: "why", notice: "The data doesn't record why this happened." }} />);
    expect(screen.getByTestId("notice")).toHaveTextContent("doesn't record why");
    expect(screen.getByTestId("verdict")).toHaveTextContent("Why: measurable factors only");
  });

  it("a vague question offers suggestions that ask with one click", async () => {
    const spy = vi.spyOn(api, "send").mockResolvedValue({ id: "a2" } as never);
    wrap(<Results a={{ ...base, status: "needs_clarification", error_code: "vague", answer_type: "vague", rows: [], chart: null,
      error: "That question doesn't say what to measure.", suggestions: ["Top 10 products by revenue", "Monthly revenue trend"] }} />);
    expect(screen.getByText("Too vague: pick one")).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: "Monthly revenue trend" }));
    await waitFor(() => expect(spy).toHaveBeenCalledWith("c1", "Monthly revenue trend"));
  });

  it("a question with two meanings asks the user, best guess first, and keeps the best guess visible", async () => {
    const spy = vi.spyOn(api, "send").mockResolvedValue({ id: "a3" } as never);
    const asked = { ...base, status: "needs_clarification" as const, error_code: "ask_user", answer_type: "ask_user" as const,
      error: "Champions by season titles or by total points?",
      suggestions: ["Which drivers won the most season titles?", "Which drivers scored the most points?"] };
    expect(verdictOf(asked)?.label).toBe("Needs your choice");
    wrap(<Results a={asked} />);
    expect(screen.getByText("Pick what you meant")).toBeInTheDocument();
    const chips = screen.getAllByRole("button", { name: /Which drivers/ });
    expect(chips[0]).toHaveAttribute("data-best-guess");
    expect(chips[0]).toHaveTextContent("best guess");
    expect(chips[1]).not.toHaveAttribute("data-best-guess");
    await userEvent.setup().click(chips[1]);
    await waitFor(() => expect(spy).toHaveBeenCalledWith("c1", "Which drivers scored the most points?"));   // the chip text, without its label
  });
});
