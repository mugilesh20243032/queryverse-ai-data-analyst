import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../shared";
import DataBrowser from "../pages/DataBrowser";
import { api } from "../services/api";
import type { SchemaTable, TableRows } from "../types/api";

const col = (name: string, type = "integer") => ({ name, type, nullable: false, description: null });
const SCHEMA: SchemaTable[] = [
  { name: "countries", kind: "table", description: "Countries", approx_rows: 38, columns: [col("country_id"), col("name", "text")], references: [], primary_key: ["country_id"] },
  { name: "invoices", kind: "table", description: "Orders", approx_rows: 25900, columns: [col("invoice_no", "text"), col("country_id")],
    references: ["country_id -> countries.country_id"], primary_key: ["invoice_no"] },
];
const page = (table: string, rows: (string | number)[][], filter: TableRows["filter"] = null): TableRows => ({
  table, columns: table === "invoices" ? ["invoice_no", "country_id"] : ["country_id", "name"], types: table === "invoices" ? ["text", "int"] : ["int", "text"],
  rows, total: rows.length, limit: 50, offset: 0, order_by: table === "invoices" ? "invoice_no" : "country_id", filter,
});

function wrap(path: string) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}><ToastProvider><MemoryRouter initialEntries={[path]}>
      <Routes><Route path="/app/data" element={<DataBrowser />} /></Routes>
    </MemoryRouter></ToastProvider></QueryClientProvider>,
  );
}

describe("Data Browser", () => {
  it("lists tables with their keys, shows rows, and follows a foreign key to the referenced row", async () => {
    vi.spyOn(api, "schema").mockResolvedValue(SCHEMA);
    const rows = vi.spyOn(api, "tableRows").mockImplementation(async (name, q) =>
      name === "invoices" ? page("invoices", [["536365", 1]]) : page("countries", [[1, "United Kingdom"]], q.filter_column ? { column: q.filter_column, value: q.filter_value! } : null));
    wrap("/app/data?table=invoices");
    const list = await screen.findByRole("list", { name: "Tables" });
    expect(await within(list).findByText("country_id")).toBeInTheDocument();        // countries primary key
    expect(within(list).getByText("1 FK")).toBeInTheDocument();                      // invoices has one foreign key
    expect(await screen.findByRole("button", { name: "→ countries.country_id" })).toBeInTheDocument();
    const grid = await screen.findByRole("table", { name: "Rows of invoices" });
    await userEvent.setup().click(within(grid).getByRole("button", { name: "1" }));   // FK value
    await waitFor(() => expect(rows).toHaveBeenLastCalledWith("countries", expect.objectContaining({ filter_column: "country_id", filter_value: "1" })));
    expect(await screen.findByRole("table", { name: "Rows of countries" })).toHaveTextContent("United Kingdom");
  });

  it("finds which tables contain a value", async () => {
    vi.spyOn(api, "schema").mockResolvedValue(SCHEMA);
    vi.spyOn(api, "tableRows").mockResolvedValue(page("invoices", []));
    vi.spyOn(api, "search").mockResolvedValue({ value: "uk", found: true, match: "initials", searched: [], tried: [],
      hits: [{ table: "countries", column: "name", matches: [["United Kingdom", 1]] }] });
    wrap("/app/data");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Find a value in any table"), "uk");
    await user.click(screen.getByRole("button", { name: "Find tables" }));
    expect(await screen.findByText(/found \(initials match\) in 1 column/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /United Kingdom · 1 row/ })).toBeInTheDocument();
  });
});
