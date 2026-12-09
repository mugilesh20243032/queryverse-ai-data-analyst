import type { Cell } from "../types/api";

export type Rec = Record<string, Cell>;
export const MAX_SERIES = 8;      // categorical palette size: a 9th series folds into "Other", never a generated colour
export const OTHER = "Other";

export const toRecords = (columns: string[], rows: Cell[][]): Rec[] => rows.map((r) => Object.fromEntries(columns.map((c, i) => [c, r[i]])));

const num = (v: Cell) => (typeof v === "number" ? v : v === null || v === "" ? 0 : Number(v) || 0);
const key = (v: Cell) => (v === null ? "(none)" : String(v));

/** Long format (x, series, y) -> wide rows {x, s1, s2...}. Series are ordered by total (desc) and capped at MAX_SERIES,
 *  the rest summed into "Other". Series order is stable per result, so colours follow the entity. */
export function pivot(records: Rec[], x: string, series: string, y: string): { data: Rec[]; keys: string[] } {
  const totals = new Map<string, number>();
  for (const r of records) totals.set(key(r[series]), (totals.get(key(r[series])) ?? 0) + Math.abs(num(r[y])));
  const ordered = [...totals.entries()].sort((a, b) => b[1] - a[1]).map(([k]) => k);
  const kept = ordered.length > MAX_SERIES ? ordered.slice(0, MAX_SERIES - 1) : ordered;
  const keep = new Set(kept);
  const byX = new Map<string, Rec>();
  for (const r of records) {
    const xv = key(r[x]);
    const row = byX.get(xv) ?? { [x]: r[x] };
    const s = keep.has(key(r[series])) ? key(r[series]) : OTHER;
    row[s] = num(row[s] ?? 0) + num(r[y]);
    byX.set(xv, row);
  }
  const keys = ordered.length > MAX_SERIES ? [...kept, OTHER] : kept;
  const data = [...byX.values()].map((row) => Object.fromEntries([[x, row[x]], ...keys.map((k) => [k, row[k] ?? 0])]));
  return { data, keys };
}

/** Equal-width bins (Sturges' rule, 5..30 bins). */
export function histogram(values: number[]): { bin: string; from: number; to: number; count: number }[] {
  const v = values.filter((x) => Number.isFinite(x));
  if (!v.length) return [];
  const min = Math.min(...v), max = Math.max(...v);
  if (min === max) return [{ bin: fmtNum(min), from: min, to: max, count: v.length }];
  const n = Math.min(30, Math.max(5, Math.ceil(Math.log2(v.length) + 1)));
  const w = (max - min) / n;
  const bins = Array.from({ length: n }, (_, i) => ({ from: min + i * w, to: min + (i + 1) * w, count: 0, bin: "" }));
  for (const x of v) bins[Math.min(n - 1, Math.floor((x - min) / w))].count++;
  return bins.map((b) => ({ ...b, bin: `${fmtNum(b.from)}–${fmtNum(b.to)}` }));
}

export interface Grid { xs: string[]; ys: string[]; cells: Map<string, number>; min: number; max: number }

export function heatmapGrid(records: Rec[], x: string, y: string, v: string): Grid {
  const sortKeys = (vals: Cell[]) => [...new Set(vals.map(key))].sort((a, b) => {
    const na = Number(a), nb = Number(b);
    return Number.isFinite(na) && Number.isFinite(nb) ? na - nb : a.localeCompare(b);
  });
  const xs = sortKeys(records.map((r) => r[x]));
  const ys = sortKeys(records.map((r) => r[y]));
  const cells = new Map<string, number>();
  for (const r of records) cells.set(`${key(r[x])}\u0000${key(r[y])}`, (cells.get(`${key(r[x])}\u0000${key(r[y])}`) ?? 0) + num(r[v]));
  const vals = [...cells.values()];
  return { xs, ys, cells, min: Math.min(...vals), max: Math.max(...vals) };
}

export function fmtNum(v: unknown): string {
  if (typeof v !== "number") return v === null || v === undefined ? "—" : String(v);
  const a = Math.abs(v);
  if (a >= 1e6) return `${(v / 1e6).toFixed(a >= 1e7 ? 0 : 1)}M`;
  if (a >= 1e4) return `${(v / 1e3).toFixed(a >= 1e5 ? 0 : 1)}k`;
  return v.toLocaleString(undefined, { maximumFractionDigits: 2 });
}

export const fmtFull = (v: unknown) => (typeof v === "number" ? v.toLocaleString(undefined, { maximumFractionDigits: 2 }) : v === null || v === undefined ? "—" : String(v));

/** Dates from the API are ISO strings; show them as yyyy-mm-dd (or yyyy-mm for month starts). */
export function fmtDate(v: unknown): string {
  const s = String(v ?? "");
  if (/^\d{4}-\d{2}-01(T00:00:00)?$/.test(s)) return s.slice(0, 7);
  return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(0, 10) : s;
}

export function toCsv(columns: string[], rows: Cell[][]): string {
  const esc = (v: Cell) => {
    const s = v === null ? "" : String(v);
    // text starting with = + - @ would run as a formula in a spreadsheet: neutralise it (numbers are left alone)
    const formula = typeof v === "string" && /^[=+\-@]/.test(s) && !/^-?\d+(\.\d+)?$/.test(s);
    return formula || /[",\n\r]/.test(s) ? `"${(formula ? "'" : "") + s.replaceAll('"', '""')}"` : s;
  };
  return [columns.map(esc).join(","), ...rows.map((r) => r.map(esc).join(","))].join("\r\n");
}

/** Sorted descending with the running share of the total: bars show each item, the line shows how fast the total accumulates. */
export function paretoData(records: Rec[], x: string, y: string, max = 25): Rec[] {
  const sorted = [...records].sort((a, b) => num(b[y]) - num(a[y]));
  const total = sorted.reduce((s, r) => s + num(r[y]), 0) || 1;
  let run = 0;
  const out = sorted.map((r) => { run += num(r[y]); return { [x]: r[x], [y]: num(r[y]), cumulative_pct: Math.round((run / total) * 1000) / 10 }; });
  if (out.length <= max) return out;
  const rest = sorted.slice(max - 1).reduce((s, r) => s + num(r[y]), 0);
  return [...out.slice(0, max - 1), { [x]: OTHER, [y]: rest, cumulative_pct: 100 }];
}

export interface BoxStats { group: string; min: number; q1: number; median: number; q3: number; max: number; n: number }

const quantile = (s: number[], p: number) => {
  const i = (s.length - 1) * p, lo = Math.floor(i), hi = Math.ceil(i);
  return s[lo] + (s[hi] - s[lo]) * (i - lo);
};

/** Five-number summary per group, from raw values ("raw") or from precomputed min/q1/median/q3/max columns ("quartiles"). */
export function boxStats(records: Rec[], x: string | undefined, ys: string[], mode: "raw" | "quartiles"): BoxStats[] {
  if (mode === "quartiles") {
    const find = (re: RegExp) => ys.find((c) => re.test(c));
    const cMin = find(/^min/i), cQ1 = find(/^(q1|p25)/i), cMed = find(/^(median|p50)/i), cQ3 = find(/^(q3|p75)/i), cMax = find(/^max/i);
    return records.map((r) => {
      const g = (c: string | undefined, fb: number) => (c ? num(r[c]) : fb);
      const med = g(cMed, NaN);
      return { group: x ? key(r[x]) : "all", min: g(cMin, med), q1: g(cQ1, med), median: med, q3: g(cQ3, med), max: g(cMax, med), n: 0 };
    }).filter((b) => Number.isFinite(b.median));
  }
  const y = ys[0];
  const groups = new Map<string, number[]>();
  for (const r of records) {
    const v = r[y];
    if (v === null || v === "" || !Number.isFinite(Number(v))) continue;
    const g = x && x !== y ? key(r[x]) : "all";
    groups.set(g, [...(groups.get(g) ?? []), Number(v)]);
  }
  return [...groups.entries()].map(([group, vals]) => {
    const s = vals.sort((a, b) => a - b);
    return { group, min: s[0], q1: quantile(s, 0.25), median: quantile(s, 0.5), q3: quantile(s, 0.75), max: s[s.length - 1], n: s.length };
  }).sort((a, b) => b.median - a.median);
}

/** Dataset spellings -> the names in the world-atlas map (Natural Earth). Unknown names are reported, not guessed. */
const COUNTRY_ALIASES: Record<string, string> = {
  usa: "United States of America", us: "United States of America", "united states": "United States of America", america: "United States of America",
  uk: "United Kingdom", "great britain": "United Kingdom", england: "United Kingdom", britain: "United Kingdom",
  eire: "Ireland", "republic of ireland": "Ireland", rsa: "South Africa", "czech republic": "Czechia",
  "korea": "South Korea", "republic of korea": "South Korea", "russian federation": "Russia", "uae": "United Arab Emirates",
  "bosnia and herzegovina": "Bosnia and Herz.", "dominican republic": "Dominican Rep.", "central african republic": "Central African Rep.",
  "ivory coast": "Côte d'Ivoire", "cote d'ivoire": "Côte d'Ivoire", "macedonia": "Macedonia", "north macedonia": "Macedonia",
};
export function countryName(v: Cell, known: Set<string>): string | null {
  const s = String(v ?? "").trim();
  if (!s) return null;
  if (known.has(s)) return s;
  const alias = COUNTRY_ALIASES[s.toLowerCase()];
  if (alias && known.has(alias)) return alias;
  const lower = [...known].find((k) => k.toLowerCase() === s.toLowerCase());
  return lower ?? null;
}
