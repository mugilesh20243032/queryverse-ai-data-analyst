import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../shared";
import { DataGrid } from "../components/DataGrid";
import { derivePipeline } from "../lib/pipeline";
import { buildModel, inferRefs } from "../lib/schema";
import { useUi } from "../lib/store";
import { api } from "../services/api";
import { CommandPalette } from "../ui/CommandPalette";
import type { AgentEvent, AgentStep, Analysis, SchemaTable } from "../types/api";

function wrap(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}><ToastProvider><MemoryRouter>{ui}</MemoryRouter></ToastProvider></QueryClientProvider>);
}

const col = (name: string, type = "integer") => ({ name, type, nullable: false, description: null });
const TABLES: SchemaTable[] = [
  { name: "countries", kind: "table", description: null, approx_rows: 38, columns: [col("country_id"), col("name", "text")], references: [] },
  { name: "invoices", kind: "table", description: null, approx_rows: 25900, columns: [col("invoice_no", "text"), col("country_id")], references: ["country_id -> countries.country_id"] },
  { name: "invoice_lines", kind: "table", description: null, approx_rows: 541909, columns: [col("line_id"), col("invoice_no", "text")], references: ["invoice_no -> invoices.invoice_no"] },
  { name: "sales", kind: "view", description: null, approx_rows: 0, columns: [col("country", "text")], references: [] },
];

describe("schema model (drives the 3D and 2D explorers)", () => {
  it("parses foreign keys, infers primary keys from FK targets and places every object", () => {
    const m = buildModel(TABLES);
    expect(m.edges).toEqual([
      { from: "invoices", fromCol: "country_id", to: "countries", toCol: "country_id" },
      { from: "invoice_lines", fromCol: "invoice_no", to: "invoices", toCol: "invoice_no" },
    ]);
    expect([...m.pk.countries]).toEqual(["country_id"]);
    expect([...m.pk.invoices]).toEqual(["invoice_no"]);
    expect([...m.pk.invoice_lines]).toEqual(["line_id"]);           // no FK target: leading *_id column
    expect(m.pk.sales.size).toBe(0);                                  // views get no key
    expect(m.fk.invoices.get("country_id")).toBe("countries.country_id");
    expect(Object.keys(m.pos).sort()).toEqual(["countries", "invoice_lines", "invoices", "sales"]);
    expect(m.pos.sales[1]).toBeGreaterThan(m.pos.invoices[1]);       // views float above tables
  });
});

describe("relationships when the database reports no foreign keys", () => {
  it("infers them from another table's leading key column and labels them inferred", () => {
    const bare = TABLES.map((t) => ({ ...t, references: [] }));
    const e = inferRefs(bare);
    expect(e).toEqual([
      { from: "invoices", fromCol: "country_id", to: "countries", toCol: "country_id", inferred: true },
      { from: "invoice_lines", fromCol: "invoice_no", to: "invoices", toCol: "invoice_no", inferred: true },
    ]);
    const m = buildModel(bare);
    expect(m.inferredEdges).toBe(true);
    expect(buildModel(TABLES).inferredEdges).toBe(false);            // declared FKs win when present
  });
});

const base = { id: "a", status: "running", kind: "question", steps: [], attempts: [], chart: null } as unknown as Analysis;
const node = (n: string, status: string, ms?: number): AgentEvent => ({ seq: 0, type: "node", node: n, status, duration_ms: ms });
const step = (s: Partial<AgentStep>): AgentStep => ({ n: 1, thought: "", action: "run_query", args: { sql: "x" }, observation: "", status: "ok", data: {}, ...s });

describe("pipeline stages follow real server events only", () => {
  it("nothing is done before the server says so", () => {
    const s = derivePipeline(base, [], [], null);
    expect(s.map((x) => x.state)).toEqual(["pending", "pending", "pending", "pending", "pending", "pending"]);
  });

  it("marks a stage active only while its node runs, with real durations", () => {
    const s = derivePipeline(base, [node("contextualize", "running"), node("contextualize", "completed", 40), node("inspect_schema", "running"),
      node("inspect_schema", "completed", 5), node("plan", "running")], [], "plan");
    expect(s[0]).toMatchObject({ state: "done", ms: 40 });
    expect(s[1].state).toBe("done");
    expect(s[2].state).toBe("active");
    expect(s[3].state).toBe("pending");
  });

  it("validation and execution are read from each step's data: an empty result shows as investigating", () => {
    const steps = [step({ data: { sql: "SELECT 1", row_count: 0, duration_ms: 12 }, status: "empty" })];
    const s = derivePipeline(base, [node("plan", "completed", 900), node("act", "completed", 30)], steps, null);
    expect(s[3].state).toBe("done");
    expect(s[4]).toMatchObject({ state: "warn", detail: "Empty result: investigating the data" });
  });

  it("a rejected query is not shown as executed; a refused request skips everything after intent", () => {
    const rejected = derivePipeline(base, [node("act", "completed")], [step({ data: {}, status: "failed" })], null);
    expect(rejected[3].state).toBe("warn");
    expect(rejected[4].state).toBe("pending");
    const refused = derivePipeline({ ...base, status: "rejected_unsafe" } as Analysis, [node("contextualize", "failed")], [], null);
    expect(refused[0].state).toBe("failed");
    expect(refused.slice(1).every((x) => x.state === "skipped")).toBe(true);
  });
});

describe("DataGrid", () => {
  it("sorts by a column, filters rows and paginates", async () => {
    useUi.setState({ pageSize: 2 });
    const rows = [["France", 51], ["Germany", 30.6], ["United Kingdom", 49.65]];
    wrap(<DataGrid columns={["country", "revenue_gbp"]} types={["text", "numeric"]} rows={rows} />);
    const user = userEvent.setup();
    const table = screen.getByRole("table", { name: "Query result" });
    expect(within(table).getAllByRole("row")).toHaveLength(3);                 // header + 2 (page size 2)
    expect(screen.getByText("Page 1 of 2")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /revenue gbp/i }));
    // numbers sort largest-first on the first click, smallest-first on the second
    expect(screen.getByRole("columnheader", { name: /revenue gbp/i })).toHaveAttribute("aria-sort", "descending");
    expect(within(table).getAllByRole("row")[1]).toHaveTextContent("France");
    await user.click(screen.getByRole("button", { name: /revenue gbp/i }));
    expect(screen.getByRole("columnheader", { name: /revenue gbp/i })).toHaveAttribute("aria-sort", "ascending");
    expect(within(table).getAllByRole("row")[1]).toHaveTextContent("Germany");
    await user.type(screen.getByLabelText("Filter rows"), "king");
    expect(within(table).getAllByRole("row")).toHaveLength(2);
    expect(screen.getByText("1 of 3 rows")).toBeInTheDocument();
  });
});

describe("Command palette", () => {
  it("lists pages and offers to ask a typed question in Query Studio", async () => {
    vi.spyOn(api, "conversations").mockResolvedValue({ items: [], total: 0, limit: 100, offset: 0 });
    wrap(<CommandPalette />);
    act(() => useUi.setState({ paletteOpen: true }));
    const input = await screen.findByRole("combobox");
    expect(screen.getByRole("option", { name: /Schema Explorer/ })).toBeInTheDocument();
    await userEvent.setup().type(input, "top products");
    expect(screen.getByRole("option", { name: /Ask: “top products”/ })).toBeInTheDocument();
  });
});
