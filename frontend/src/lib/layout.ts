import type { SchemaModel } from "./schema";
import type { SchemaTable } from "../types/api";

/* ------------------------------------------------------------------ ER diagram (2D) */
export const CARD_W = 236;
export const HEADER_H = 34;
export const ROW_H = 20;
export const MAX_ROWS = 14;
const GAP_X = 110;
const GAP_Y = 28;

export interface Box { name: string; x: number; y: number; w: number; h: number; shown: string[]; hidden: number }
export interface Wire { from: string; fromCol: string; to: string; toCol: string; d: string }
export interface Diagram { boxes: Record<string, Box>; wires: Wire[]; width: number; height: number }

/** Columns shown on a card: keys first, then the rest, capped (the inspector lists everything). */
export function cardColumns(t: SchemaTable, model: SchemaModel): string[] {
  const pk = model.pk[t.name] ?? new Set<string>();
  const fk = model.fk[t.name] ?? new Map<string, string>();
  const keyed = t.columns.filter((c) => pk.has(c.name) || fk.has(c.name)).map((c) => c.name);
  const rest = t.columns.filter((c) => !pk.has(c.name) && !fk.has(c.name)).map((c) => c.name);
  return [...keyed, ...rest].slice(0, MAX_ROWS);
}

/**
 * Layered layout (Sugiyama-style, simplified): a table referenced by others sits LEFT of the tables that reference it,
 * so every relationship line runs right-to-left from a foreign-key column to the key it points at. Cycles (e.g. store <->
 * staff) are broken. Within a column, cards are ordered by the average position of their neighbours to reduce crossings.
 */
export function erdLayout(model: SchemaModel, showViews: boolean): Diagram {
  const tables = model.tables.filter((t) => showViews || t.kind === "table");
  const names = new Set(tables.map((t) => t.name));
  const edges = model.edges.filter((e) => names.has(e.from) && names.has(e.to) && e.from !== e.to);
  const parents = new Map<string, string[]>();
  for (const t of tables) parents.set(t.name, []);
  for (const e of edges) parents.get(e.from)!.push(e.to);

  const rank = new Map<string, number>();
  const visiting = new Set<string>();
  const rankOf = (n: string): number => {
    if (rank.has(n)) return rank.get(n)!;
    if (visiting.has(n)) return 0;                               // cycle: ignore the back edge
    visiting.add(n);
    const r = Math.max(-1, ...parents.get(n)!.map(rankOf)) + 1;
    visiting.delete(n);
    rank.set(n, r);
    return r;
  };
  tables.filter((t) => t.kind === "table").forEach((t) => rankOf(t.name));
  const maxRank = Math.max(0, ...[...rank.values()]);
  tables.filter((t) => t.kind !== "table").forEach((t) => rank.set(t.name, maxRank + 1));   // views get their own column

  const layers: string[][] = [];
  for (const t of tables) (layers[rank.get(t.name)!] ??= []).push(t.name);
  const heightOf = (n: string) => {
    const t = tables.find((x) => x.name === n)!;
    return HEADER_H + Math.min(t.columns.length, MAX_ROWS) * ROW_H + (t.columns.length > MAX_ROWS ? ROW_H : 0) + 8;
  };
  const center = new Map<string, number>();
  const place = () => {
    for (const layer of layers) {
      if (!layer) continue;
      let y = 0;
      for (const n of layer) { center.set(n, y + heightOf(n) / 2); y += heightOf(n) + GAP_Y; }
    }
  };
  layers.forEach((l) => l?.sort());
  place();
  for (let pass = 0; pass < 4; pass++) {          // barycenter ordering, alternating sweeps
    const order = pass % 2 === 0 ? layers : [...layers].reverse();
    for (const layer of order) {
      if (!layer) continue;
      const bary = (n: string) => {
        const nb = edges.filter((e) => e.from === n || e.to === n).map((e) => center.get(e.from === n ? e.to : e.from) ?? 0);
        return nb.length ? nb.reduce((a, b) => a + b, 0) / nb.length : center.get(n) ?? 0;
      };
      layer.sort((a, b) => bary(a) - bary(b));
    }
    place();
  }
  const totalH = Math.max(...layers.filter(Boolean).map((l) => l.reduce((s, n) => s + heightOf(n) + GAP_Y, -GAP_Y)));
  const boxes: Record<string, Box> = {};
  layers.forEach((layer, i) => {
    if (!layer) return;
    const used = layer.reduce((s, n) => s + heightOf(n) + GAP_Y, -GAP_Y);
    let y = (totalH - used) / 2;                     // centre each column vertically
    for (const n of layer) {
      const t = tables.find((x) => x.name === n)!;
      const shown = cardColumns(t, model);
      boxes[n] = { name: n, x: i * (CARD_W + GAP_X), y, w: CARD_W, h: heightOf(n), shown, hidden: Math.max(0, t.columns.length - shown.length) };
      y += heightOf(n) + GAP_Y;
    }
  });
  const rowY = (b: Box, col: string) => {
    const i = b.shown.indexOf(col);
    return b.y + (i < 0 ? HEADER_H / 2 : HEADER_H + i * ROW_H + ROW_H / 2);
  };
  const wires: Wire[] = edges.map((e) => {
    const a = boxes[e.from], b = boxes[e.to];
    const y1 = rowY(a, e.fromCol), y2 = rowY(b, e.toCol);
    let d: string;
    if (b.x + b.w <= a.x) {                         // normal: parent column to the left
      const x1 = a.x, x2 = b.x + b.w, mx = (x1 + x2) / 2;
      d = `M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}`;
    } else {                                          // same column or cycle: loop out to the right
      const x1 = a.x + a.w, x2 = b.x + b.w, out = Math.max(x1, x2) + 46;
      d = `M${x1},${y1} C${out},${y1} ${out},${y2} ${x2},${y2}`;
    }
    return { ...e, d };
  });
  const width = Math.max(...Object.values(boxes).map((b) => b.x + b.w)) + 60;
  return { boxes, wires, width, height: totalH };
}

/* ------------------------------------------------------------------ force layout (3D) */
/** Deterministic force-directed layout: linked tables pull together, all tables push apart; views float in a ring above. */
export function forceLayout3d(tables: SchemaTable[], edges: { from: string; to: string }[]): Record<string, [number, number, number]> {
  const base = tables.filter((t) => t.kind === "table");
  const n = base.length;
  const idx = new Map(base.map((t, i) => [t.name, i]));
  let seed = 7;
  const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647 - 0.5; };
  const p = base.map(() => [rnd() * 20, rnd() * 6, rnd() * 20]);
  const links = edges.filter((e) => idx.has(e.from) && idx.has(e.to) && e.from !== e.to).map((e) => [idx.get(e.from)!, idx.get(e.to)!]);
  const ideal = 10;
  for (let it = 0; it < 400; it++) {
    const f = p.map(() => [0, 0, 0]);
    for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) {
      const d = [p[i][0] - p[j][0], p[i][1] - p[j][1], p[i][2] - p[j][2]];
      const dist = Math.max(0.5, Math.hypot(d[0], d[1], d[2]));
      const rep = (ideal * ideal) / (dist * dist);
      for (let k = 0; k < 3; k++) { f[i][k] += (d[k] / dist) * rep; f[j][k] -= (d[k] / dist) * rep; }
    }
    for (const [a, b] of links) {
      const d = [p[b][0] - p[a][0], p[b][1] - p[a][1], p[b][2] - p[a][2]];
      const dist = Math.max(0.5, Math.hypot(d[0], d[1], d[2]));
      const att = (dist - ideal) * 0.08;
      for (let k = 0; k < 3; k++) { f[a][k] += (d[k] / dist) * att; f[b][k] -= (d[k] / dist) * att; }
    }
    const cool = 0.35 * (1 - it / 400) + 0.02;
    for (let i = 0; i < n; i++) for (let k = 0; k < 3; k++) {
      const flat = k === 1 ? 0.35 : 1;                 // keep it a wide, shallow cloud: easier to read than a ball
      p[i][k] += Math.max(-2, Math.min(2, (f[i][k] - p[i][k] * 0.01) * cool)) * flat;
    }
  }
  const pos: Record<string, [number, number, number]> = {};
  base.forEach((t, i) => { pos[t.name] = [p[i][0], p[i][1], p[i][2]]; });
  const views = tables.filter((t) => t.kind !== "table");
  const r = Math.max(10, ideal * Math.sqrt(Math.max(1, n)) * 0.55);
  views.forEach((t, i) => {
    const a = (i / Math.max(1, views.length)) * Math.PI * 2;
    pos[t.name] = [Math.cos(a) * r, 9, Math.sin(a) * r];
  });
  return pos;
}
