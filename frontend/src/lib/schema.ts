import type { SchemaTable } from "../types/api";
import { forceLayout3d } from "./layout";

/** `inferred`: not reported by the database, derived from column names (see buildModel). */
export interface Edge { from: string; fromCol: string; to: string; toCol: string; inferred?: boolean }
export interface SchemaModel {
  tables: SchemaTable[];
  edges: Edge[];
  /** table -> primary-key columns. The API reports no primary keys: a PK is INFERRED from being a relationship target
   *  (or, failing that, a leading `<x>_id` column). The UI labels these as inferred. */
  pk: Record<string, Set<string>>;
  fk: Record<string, Map<string, string>>;      // table -> column -> "table.col"
  inferredEdges: boolean;                          // true when relationships had to be derived from column names
  inferredPk: boolean;                             // true when the API reported no primary keys
  pos: Record<string, [number, number, number]>;
}

export function parseRefs(t: SchemaTable): Edge[] {
  return t.references.flatMap((r) => {
    const m = r.match(/^\s*(\w+)\s*->\s*(\w+)\.(\w+)\s*$/);
    return m ? [{ from: t.name, fromCol: m[1], to: m[2], toCol: m[3] }] : [];
  });
}

/** When the database reports no foreign keys (e.g. a read-only role can't see constraints in information_schema),
 *  infer them by naming convention: a column with the same name as ANOTHER table's leading key column
 *  (invoices.country_id -> countries.country_id, invoice_lines.stock_code -> products.stock_code). Views are skipped. */
export function inferRefs(tables: SchemaTable[]): Edge[] {
  const keyOf = new Map<string, string>();
  for (const t of tables) if (t.kind === "table" && t.columns[0]) keyOf.set(t.columns[0].name, t.name);
  const out: Edge[] = [];
  for (const t of tables) {
    if (t.kind !== "table") continue;
    t.columns.forEach((c, i) => {
      const target = keyOf.get(c.name);
      if (target && target !== t.name && !(i === 0 && keyOf.get(c.name) === t.name)) out.push({ from: t.name, fromCol: c.name, to: target, toCol: c.name, inferred: true });
    });
  }
  return out;
}

export function buildModel(tables: SchemaTable[]): SchemaModel {
  const declared = tables.flatMap(parseRefs).filter((e) => tables.some((t) => t.name === e.to));
  const edges = declared.length ? declared : inferRefs(tables);
  const pk: SchemaModel["pk"] = {};
  const fk: SchemaModel["fk"] = {};
  for (const t of tables) { pk[t.name] = new Set(); fk[t.name] = new Map(); }
  const declaredPk = tables.some((t) => t.primary_key?.length);
  for (const t of tables) (t.primary_key ?? []).forEach((c) => pk[t.name].add(c));
  for (const e of edges) {
    if (!declaredPk) pk[e.to]?.add(e.toCol);
    fk[e.from]?.set(e.fromCol, `${e.to}.${e.toCol}`);
  }
  for (const t of tables) {
    if (!declaredPk && t.kind === "table" && !pk[t.name].size && t.columns[0]?.name.endsWith("_id")) pk[t.name].add(t.columns[0].name);
  }
  return { tables, edges, pk, fk, pos: forceLayout3d(tables, edges), inferredEdges: !declared.length && edges.length > 0, inferredPk: !declaredPk };
}

/** Deterministic 3D layout: the most connected table in the middle, the rest on a tilted ring; views float above. */
export function layout(tables: SchemaTable[], edges: Edge[]): SchemaModel["pos"] {
  const degree = (n: string) => edges.filter((e) => e.from === n || e.to === n).length;
  const base = tables.filter((t) => t.kind === "table").sort((a, b) => degree(b.name) - degree(a.name) || a.name.localeCompare(b.name));
  const views = tables.filter((t) => t.kind !== "table");
  const pos: SchemaModel["pos"] = {};
  if (base[0]) pos[base[0].name] = [0, 0, 0];
  const ring = base.slice(1);
  ring.forEach((t, i) => {
    const a = (i / Math.max(1, ring.length)) * Math.PI * 2 + 0.4;
    pos[t.name] = [Math.cos(a) * 10, Math.sin(a * 2) * 1.4, Math.sin(a) * 7.5];
  });
  views.forEach((t, i) => { pos[t.name] = [-3 + i * 7, 7.5, -3]; });
  return pos;
}

/** Postgres row estimates are 0 until statistics are collected: say so instead of showing "0 rows". */
export function rowsLabel(n: number): string {
  return n > 0 ? `${n.toLocaleString()} rows (approx.)` : "row estimate not collected yet";
}

/** Same layout projected to 2D for the SVG fallback (x, z -> left, top). */
export function layout2d(model: SchemaModel, w: number, h: number): Record<string, [number, number]> {
  const pts = Object.entries(model.pos);
  const xs = pts.map(([, p]) => p[0]);
  const zs = pts.map(([, p]) => p[2] - p[1] * 0.9);
  const [minX, maxX, minZ, maxZ] = [Math.min(...xs), Math.max(...xs), Math.min(...zs), Math.max(...zs)];
  const out: Record<string, [number, number]> = {};
  for (const [n, p] of pts) {
    out[n] = [60 + ((p[0] - minX) / Math.max(1, maxX - minX)) * (w - 120), 50 + ((p[2] - p[1] * 0.9 - minZ) / Math.max(1, maxZ - minZ)) * (h - 100)];
  }
  return out;
}
