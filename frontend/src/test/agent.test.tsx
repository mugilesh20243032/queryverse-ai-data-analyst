import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { ApiError, ToastProvider } from "../shared";
import { AgentTrace } from "../components/AgentTrace";
import { reduceEvents } from "../hooks/queries";
import { histogram, pivot, toCsv, toRecords } from "../lib/chartData";
import { AuthProvider } from "../app/auth";
import Login from "../pages/Login";
import { api } from "../services/api";
import type { AgentEvent, AgentStep } from "../types/api";

function wrap(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}><ToastProvider><MemoryRouter>{ui}</MemoryRouter></ToastProvider></QueryClientProvider>);
}

const emptyStep: AgentStep = {
  n: 1, thought: "Filter to the UK.", action: "run_query", args: { sql: "SELECT SUM(line_total) FROM sales WHERE country = 'UK'" },
  observation: "The query returned no rows.", status: "empty", duration_ms: 40,
  data: { sql: "SELECT SUM(line_total) FROM retail.sales WHERE country = 'UK' LIMIT 500",
    diagnosis: { verdict: "culprit_found", summary: "A filter matches no rows, but similar values exist.", searched: ["sales.country"],
      suggestions: ["sales.country has 'United Kingdom' (3) — use one of these instead of 'UK'"],
      probes: [{ label: "filter alone: country = 'UK'", count: 0, note: "" }] } },
};

describe("live agent events", () => {
  it("folds streamed thoughts into the current step and drops them once the step completes", () => {
    const ev: AgentEvent[] = [
      { seq: 1, type: "node", node: "plan", status: "running", step: 1 },
      { seq: 2, type: "thought", phase: "plan", step: 1, text: "Filter to", status: "streaming" },
      { seq: 3, type: "thought", phase: "plan", step: 1, text: "Filter to the UK.", status: "done", action: "run_query" },
    ];
    const mid = reduceEvents(ev);
    expect(mid.thinking).toEqual({ step: 1, text: "Filter to the UK.", action: "run_query", done: true });
    expect(mid.node).toBe("plan");
    const after = reduceEvents([...ev, { seq: 4, type: "step", step: emptyStep, status: "empty" },
      { seq: 5, type: "thought", phase: "explain", text: "The UK spent", status: "streaming" }]);
    expect(after.thinking).toBeNull();
    expect(after.steps).toHaveLength(1);
    expect(after.summaryDraft).toBe("The UK spent");
  });
});

describe("AgentTrace", () => {
  it("streams the current thought and shows the database diagnosis of an empty result", () => {
    wrap(<AgentTrace steps={[emptyStep]} running
      live={{ steps: [emptyStep], thinking: { step: 2, text: "Use 'United Kingdom'", done: false }, context: null, summaryDraft: null, node: "plan", nodes: [], events: [], connection: "open" }} />);
    expect(screen.getByText("Use 'United Kingdom'")).toHaveClass("thinking-caret");
    expect(screen.getByText("Thinking…")).toBeInTheDocument();
    expect(screen.getByText("no rows: investigating")).toBeInTheDocument();
    expect(screen.getByText("found why: retrying with real values")).toBeInTheDocument();
    expect(screen.getByText(/use one of these instead of 'UK'/)).toBeInTheDocument();
  });

  it("collapses a finished investigation behind a toggle", async () => {
    wrap(<AgentTrace steps={[emptyStep]} running={false} collapsible />);
    expect(screen.queryByText(/Filter to the UK/)).toBeNull();
    await userEvent.setup().click(screen.getByRole("button", { name: "Show steps" }));
    expect(screen.getByText(/Filter to the UK/)).toBeInTheDocument();
  });
});

describe("chart data", () => {
  it("pivots long results into series, ordered by size, folding extras into Other", () => {
    const rows = Array.from({ length: 10 }, (_, i) => ["2011-01-01", `C${i}`, 10 - i]);
    const { data, keys } = pivot(toRecords(["month", "country", "revenue"], rows), "month", "country", "revenue");
    expect(keys).toHaveLength(8);
    expect(keys[0]).toBe("C0");
    expect(keys.at(-1)).toBe("Other");
    expect(data[0].Other).toBe(3 + 2 + 1);       // C7, C8, C9
  });

  it("bins numbers for a histogram and escapes CSV safely", () => {
    const bins = histogram(Array.from({ length: 64 }, (_, i) => i));
    expect(bins.reduce((s, b) => s + b.count, 0)).toBe(64);
    expect(bins.length).toBe(7);
    expect(toCsv(["name", "n"], [["=HYPERLINK(1)", -5], ['a "b"', 2]])).toBe('name,n\r\n"\'=HYPERLINK(1)",-5\r\n"a ""b""",2');
  });
});

describe("Login", () => {
  it("shows the server's error and clears the password", async () => {
    vi.spyOn(api, "me").mockRejectedValue(new ApiError(401, "unauthorized", "Please sign in."));
    vi.spyOn(api, "login").mockRejectedValue(new ApiError(401, "unauthorized", "Wrong username or password."));
    wrap(<AuthProvider><Login /></AuthProvider>);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Username"), "admin");
    await user.type(screen.getByLabelText("Password"), "nope");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Wrong username or password."));
    expect(screen.getByLabelText("Password")).toHaveValue("");
  });
});
