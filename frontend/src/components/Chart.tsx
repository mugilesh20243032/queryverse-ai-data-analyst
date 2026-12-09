import { lazy, Suspense, useMemo, useRef, useState, type ReactElement, type ReactNode } from "react";
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell as PieCell, ComposedChart, LabelList, Legend, Line, LineChart, Pie, PieChart, ReferenceLine,
  ResponsiveContainer, Scatter, ScatterChart, Tooltip, Treemap, XAxis, YAxis, ZAxis,
} from "recharts";
import { AnimatedCard, MetricCard, StaggeredList, cx, useToast } from "../shared";
import { useSetChart } from "../hooks/queries";
import { boxStats, fmtDate, fmtFull, fmtNum, heatmapGrid, histogram, MAX_SERIES, OTHER, paretoData, pivot, toCsv, toRecords, type Rec } from "../lib/chartData";
import type { Analysis, ChartType } from "../types/api";

export const SERIES = Array.from({ length: MAX_SERIES }, (_, i) => `var(--series-${i + 1})`);
export const CHART_LABEL: Record<ChartType, string> = {
  metric: "Numbers", bar: "Bars", hbar: "Horizontal bars", line: "Line", area: "Area", donut: "Donut", stacked_bar: "Stacked bars",
  grouped_bar: "Grouped bars", heatmap: "Heatmap", scatter: "Scatter", histogram: "Histogram", treemap: "Treemap", pareto: "Pareto",
  combo: "Bar + line", bubble: "Bubble", box: "Box plot", map: "Map", table: "Table only",
};
/** One line per chart type: what it is good at. Shown on the switcher so a reader knows why to pick it. */
export const CHART_HINT: Record<ChartType, string> = {
  metric: "Single numbers, read directly", bar: "Compare values across categories", hbar: "Compare many or long-named categories",
  line: "Change over time", area: "Change over time with volume", donut: "Shares of a whole (few parts)",
  stacked_bar: "Totals and their parts", grouped_bar: "Compare series side by side", heatmap: "Two dimensions at once",
  scatter: "Relationship between two measures", histogram: "How values are spread", treemap: "Shares of a whole (many parts)",
  pareto: "How concentrated the total is (top items vs the rest)", combo: "Two measures on different scales",
  bubble: "Three measures: x, y and size", box: "Spread and outliers per group", map: "Values by country",
  table: "The raw rows",
};
const DOM_TYPES = new Set<ChartType>(["heatmap", "box", "map"]);   // drawn without Recharts (no ResponsiveContainer)
const WorldMap = lazy(() => import("./WorldMap"));
const human = (c: string) => c.replaceAll("_", " ");
const tip = {
  contentStyle: { background: "rgb(var(--surface))", border: "1px solid rgb(var(--line))", borderRadius: 8, fontSize: 12 },
  labelStyle: { color: "rgb(var(--ink))", fontWeight: 600 }, itemStyle: { color: "rgb(var(--ink))" },
};
const axis = { tick: { fill: "rgb(var(--muted))", fontSize: 12 }, stroke: "var(--chart-axis)", tickLine: false };
const grid = <CartesianGrid stroke="var(--chart-grid)" vertical={false} />;

export function normaliseType(t: string | undefined): ChartType {
  if (t === "pie") return "donut";
  if (t === "metrics") return "metric";
  return t && t in CHART_LABEL ? (t as ChartType) : "table";
}

function download(name: string, blob: Blob) {
  const url = URL.createObjectURL(blob);
  const link = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Serialise the chart's SVG with CSS variables resolved (an exported image can't see the page's stylesheet). */
export async function exportPng(root: HTMLElement, name: string) {
  const svg = root.querySelector("svg.recharts-surface, svg[data-export]") as SVGSVGElement | null;
  if (!svg) throw new Error("This chart type can't be exported as an image; download the CSV instead.");
  const css = getComputedStyle(document.documentElement);
  const markup = new XMLSerializer().serializeToString(svg).replace(/var\((--[\w-]+)\)/g, (_, v: string) => css.getPropertyValue(v).trim() || "#888");
  const { width, height } = svg.getBoundingClientRect();
  const img = new Image();
  const src = URL.createObjectURL(new Blob([markup], { type: "image/svg+xml" }));
  await new Promise<void>((ok, fail) => { img.onload = () => ok(); img.onerror = () => fail(new Error("Couldn't render the image")); img.src = src; });
  const canvas = document.createElement("canvas");
  const scale = 2;
  canvas.width = width * scale;
  canvas.height = height * scale;
  const ctx = canvas.getContext("2d")!;
  ctx.fillStyle = `rgb(${css.getPropertyValue("--surface").trim().replaceAll(" ", ",")})`;
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.scale(scale, scale);
  ctx.drawImage(img, 0, 0, width, height);
  URL.revokeObjectURL(src);
  await new Promise<void>((ok) => canvas.toBlob((b) => { if (b) download(`${name}.png`, b); ok(); }, "image/png"));
}

/** Category label on one line, right-aligned and shortened: Recharts' default tick wraps long names onto bars. */
function OneLineTick({ x = 0, y = 0, payload }: { x?: number; y?: number; payload?: { value: unknown } }) {
  const v = String(payload?.value ?? "");
  return (
    <text x={x} y={y} dy={4} textAnchor="end" fontSize={12} fill="rgb(var(--muted))">
      <title>{v}</title>
      {v.length > 26 ? `${v.slice(0, 25)}…` : v}
    </text>
  );
}

function foldTop(data: Rec[], x: string, y: string, n = MAX_SERIES): Rec[] {
  const sorted = [...data].sort((a, b) => Number(b[y] ?? 0) - Number(a[y] ?? 0));
  if (sorted.length <= n) return sorted;
  const rest = sorted.slice(n - 1).reduce((s, r) => s + Number(r[y] ?? 0), 0);
  return [...sorted.slice(0, n - 1), { [x]: OTHER, [y]: rest }];
}

function Heatmap({ data, x, y, v }: { data: Rec[]; x: string; y: string; v: string }) {
  const g = useMemo(() => heatmapGrid(data, x, y, v), [data, x, y, v]);
  const [hover, setHover] = useState<string | null>(null);
  const t = (n: number) => (g.max === g.min ? 1 : (n - g.min) / (g.max - g.min));
  return (
    <div className="flex h-full flex-col gap-2 overflow-auto text-xs">
      <div className="grid gap-[2px]" style={{ gridTemplateColumns: `minmax(4rem, max-content) repeat(${g.xs.length}, minmax(1.75rem, 1fr))` }}
        role="table" aria-label={`${human(v)} by ${human(x)} and ${human(y)}`}>
        <div role="row" className="contents">
          <span role="columnheader" className="text-muted">{human(y)} \ {human(x)}</span>
          {g.xs.map((xv) => <span role="columnheader" key={xv} className="truncate text-center text-muted">{fmtDate(xv)}</span>)}
        </div>
        {g.ys.map((yv) => (
          <div role="row" className="contents" key={yv}>
            <span role="rowheader" className="truncate pr-2 text-muted">{yv}</span>
            {g.xs.map((xv) => {
              const k = `${xv}\u0000${yv}`;
              const n = g.cells.get(k);
              return (
                <span role="cell" key={k} tabIndex={n === undefined ? -1 : 0} aria-label={`${human(x)} ${xv}, ${human(y)} ${yv}: ${fmtFull(n ?? null)}`}
                  onMouseEnter={() => setHover(k)} onMouseLeave={() => setHover(null)} onFocus={() => setHover(k)} onBlur={() => setHover(null)}
                  className={cx("h-7 rounded-[3px] outline-none", hover === k && "ring-2 ring-ink/60")}
                  style={{ background: n === undefined ? "rgb(var(--surface-2))" : `color-mix(in oklab, var(--seq-hi) ${Math.round(t(n) * 100)}%, var(--seq-lo))` }} />
              );
            })}
          </div>
        ))}
      </div>
      <div className="mt-auto flex items-center gap-3 text-muted" aria-hidden>
        <span>{fmtNum(g.min)}</span>
        <span className="h-2 w-40 rounded-full" style={{ background: "linear-gradient(90deg, var(--seq-lo), var(--seq-hi))" }} />
        <span>{fmtNum(g.max)}</span>
        <span className="ml-auto text-ink">{hover ? (() => { const [xv, yv] = hover.split("\u0000"); return `${fmtDate(xv)} · ${yv}: ${fmtFull(g.cells.get(hover) ?? null)}`; })() : `Hover a cell for its ${human(v)}`}</span>
      </div>
    </div>
  );
}

function BoxPlot({ data, x, ys, mode }: { data: Rec[]; x?: string; ys: string[]; mode: "raw" | "quartiles" }) {
  const boxes = useMemo(() => boxStats(data, x, ys, mode).slice(0, 20), [data, x, ys, mode]);
  if (!boxes.length) return <p className="text-sm text-muted">No numeric values to summarise.</p>;
  const lo = Math.min(...boxes.map((b) => b.min)), hi = Math.max(...boxes.map((b) => b.max));
  const pos = (v: number) => `${hi === lo ? 50 : ((v - lo) / (hi - lo)) * 100}%`;
  const what = human(mode === "raw" ? ys[0] : ys.find((c) => /median|p50/i.test(c)) ?? ys[0]);
  return (
    <div className="flex h-full flex-col gap-1.5 overflow-auto text-xs" role="list" aria-label={`Spread of ${what}${x ? ` by ${human(x)}` : ""}`}>
      {boxes.map((b) => (
        <div key={b.group} role="listitem" className="grid grid-cols-[minmax(5rem,12rem)_1fr] items-center gap-3"
          aria-label={`${b.group}: min ${fmtFull(b.min)}, median ${fmtFull(b.median)}, max ${fmtFull(b.max)}`}>
          <span className="truncate text-right text-muted" title={b.group}>{b.group}{b.n ? ` (${b.n})` : ""}</span>
          <div className="relative h-6" title={`min ${fmtFull(b.min)} · q1 ${fmtFull(b.q1)} · median ${fmtFull(b.median)} · q3 ${fmtFull(b.q3)} · max ${fmtFull(b.max)}`}>
            <span className="absolute top-1/2 h-px bg-[var(--chart-axis)]" style={{ left: pos(b.min), width: `calc(${pos(b.max)} - ${pos(b.min)})` }} />
            <span className="absolute top-1 bottom-1 rounded-sm border" style={{ left: pos(b.q1), width: `max(2px, calc(${pos(b.q3)} - ${pos(b.q1)}))`, background: "color-mix(in oklab, var(--series-1) 35%, transparent)", borderColor: "var(--series-1)" }} />
            <span className="absolute top-0.5 bottom-0.5 w-0.5 bg-ink" style={{ left: pos(b.median) }} />
          </div>
        </div>
      ))}
      <div className="grid grid-cols-[minmax(5rem,12rem)_1fr] gap-3 text-muted">
        <span />
        <span className="flex justify-between"><span>{fmtNum(lo)}</span><span>{what}: whiskers min–max, box middle half, line median</span><span>{fmtNum(hi)}</span></span>
      </div>
    </div>
  );
}

/** Which columns a point chart plots: a numeric x, or the first two measures when x is a label. */
function pointAxes(a: Analysis, x: string, ys: string[]) {
  const numeric = (col: string) => ["int", "float", "numeric"].includes(a.column_types[a.columns.indexOf(col)] ?? "");
  if (numeric(x)) return { px: x, py: ys.find((y) => y !== x) ?? ys[0], label: a.chart?.label };
  return { px: ys[0], py: ys[1] ?? ys[0], label: a.chart?.label ?? x };
}

const pctCol = (c: string) => /(^|_)(pct|percent|percentage|share|ratio)($|_)/i.test(c);
function axisFmt(col: string | undefined, records: Rec[]) {
  if (!col || !pctCol(col)) return fmtNum;
  const max = Math.max(...records.map((r) => Math.abs(Number(r[col]) || 0)));
  return (v: unknown) => `${fmtNum(typeof v === "number" && max <= 1.5 ? Math.round(v * 1000) / 10 : v)}%`;
}

function TreeTile(props: { x?: number; y?: number; width?: number; height?: number; name?: string; index?: number; value?: number }) {
  const { x = 0, y = 0, width = 0, height = 0, name = "", index = 0, value } = props;
  const fits = width > 60 && height > 28;
  return (
    <g>
      <rect x={x} y={y} width={width} height={height} fill={SERIES[index % SERIES.length]} stroke="rgb(var(--surface))" strokeWidth={2} rx={3} />
      {fits && <text x={x + 6} y={y + 16} fontSize={12} fill="#fff" fontWeight={600}>{name.length > width / 7 ? `${name.slice(0, Math.max(3, Math.floor(width / 7) - 1))}…` : name}</text>}
      {fits && height > 44 && <text x={x + 6} y={y + 32} fontSize={11} fill="#fff" opacity={0.85}>{fmtNum(value)}</text>}
    </g>
  );
}

export function Plot({ type, a, records }: { type: ChartType; a: Analysis; records: Rec[] }): ReactNode {
  const c = a.chart!;
  const x = c.x ?? a.columns[0];
  const ys = c.y ?? [];
  const xTemporal = ["timestamp", "date"].includes(a.column_types[a.columns.indexOf(x)] ?? "");
  const xFmt = (v: unknown) => (xTemporal ? fmtDate(v) : String(v).length > 22 ? `${String(v).slice(0, 21)}…` : String(v));
  const { data, keys } = c.series && ys[0] ? pivot(records, x, c.series, ys[0]) : { data: records, keys: ys };
  const many = data.length > 8;
  const legend = keys.length > 1 ? <Legend wrapperStyle={{ fontSize: 12, color: "rgb(var(--muted))" }} formatter={(v: string) => human(v)} /> : null;
  const tooltip = <Tooltip {...tip} formatter={(v: unknown, n: unknown) => [fmtFull(v), human(String(n))]} labelFormatter={(l: unknown) => xFmt(l)} cursor={{ fill: "rgb(var(--surface-2))" }} />;

  if (type === "heatmap" && c.series && ys[0]) return <Heatmap data={records} x={x} y={c.series} v={ys[0]} />;
  if (type === "line" || type === "area") {
    const Chart = type === "line" ? LineChart : AreaChart;
    return (
      <Chart data={data} margin={{ top: 8, right: 16, left: 4, bottom: 4 }}>
        {grid}
        <XAxis dataKey={x} {...axis} tickFormatter={xFmt} minTickGap={16} />
        <YAxis {...axis} tickFormatter={fmtNum} width={64} axisLine={false} />
        <Tooltip {...tip} formatter={(v: unknown, n: unknown) => [fmtFull(v), human(String(n))]} labelFormatter={(l: unknown) => xFmt(l)} />
        {legend}
        {keys.map((k, i) => type === "line"
          ? <Line key={k} type="monotone" dataKey={k} name={k} stroke={SERIES[i]} strokeWidth={2} dot={data.length <= 24 ? { r: 3, strokeWidth: 0, fill: SERIES[i] } : false} activeDot={{ r: 5, stroke: "rgb(var(--surface))", strokeWidth: 2 }} animationDuration={500} />
          : <Area key={k} type="monotone" dataKey={k} name={k} stroke={SERIES[i]} strokeWidth={2} fill={SERIES[i]} fillOpacity={c.series ? 0.55 : 0.15} stackId={c.series ? "s" : undefined} animationDuration={500} />)}
      </Chart>
    );
  }
  if (type === "treemap") {
    const y = ys[0];
    const tiles = foldTop(records, x, y, 30).map((r) => ({ name: String(r[x] ?? "(none)"), size: Number(r[y]) || 0 }));
    return (
      <Treemap data={tiles} dataKey="size" nameKey="name" content={<TreeTile />} isAnimationActive={false}>
        <Tooltip {...tip} formatter={(v: unknown) => [fmtFull(v), human(y)]} />
      </Treemap>
    );
  }
  if (type === "pareto") {
    const y = ys[0];
    const rows = paretoData(records, x, y);
    return (
      <ComposedChart data={rows} margin={{ top: 8, right: 8, left: 4, bottom: rows.length > 8 ? 56 : 4 }}>
        {grid}
        <XAxis dataKey={x} {...axis} interval={0} angle={rows.length > 8 ? -35 : 0} textAnchor={rows.length > 8 ? "end" : "middle"} tickFormatter={xFmt} height={rows.length > 8 ? 70 : 30} />
        <YAxis yAxisId="v" {...axis} tickFormatter={fmtNum} width={64} axisLine={false} />
        <YAxis yAxisId="p" orientation="right" domain={[0, 100]} {...axis} tickFormatter={(v: number) => `${v}%`} width={44} axisLine={false} />
        <Tooltip {...tip} formatter={(v: unknown, n: unknown) => (n === "cumulative_pct" ? [`${v}%`, "cumulative share"] : [fmtFull(v), human(String(n))])} labelFormatter={(l: unknown) => xFmt(l)} cursor={{ fill: "rgb(var(--surface-2))" }} />
        <ReferenceLine yAxisId="p" y={80} stroke="var(--chart-axis)" strokeDasharray="4 4" label={{ value: "80%", position: "insideTopRight", fill: "rgb(var(--muted))", fontSize: 11 }} />
        <Bar yAxisId="v" dataKey={y} name={y} fill={SERIES[0]} radius={[4, 4, 0, 0]} animationDuration={500} />
        <Line yAxisId="p" dataKey="cumulative_pct" name="cumulative_pct" stroke={SERIES[1]} strokeWidth={2} dot={{ r: 2.5, strokeWidth: 0, fill: SERIES[1] }} animationDuration={500} />
      </ComposedChart>
    );
  }
  if (type === "combo" && ys.length >= 2) {
    const [left, right] = ys;
    return (
      <ComposedChart data={records} margin={{ top: 8, right: 8, left: 4, bottom: !xTemporal && many ? 56 : 4 }}>
        {grid}
        <XAxis dataKey={x} {...axis} tickFormatter={xFmt} minTickGap={xTemporal ? 16 : 0} interval={xTemporal ? "preserveStartEnd" : 0}
          angle={!xTemporal && many ? -35 : 0} textAnchor={!xTemporal && many ? "end" : "middle"} height={!xTemporal && many ? 70 : 30} />
        <YAxis yAxisId="l" {...axis} tickFormatter={axisFmt(left, records)} width={64} axisLine={false} stroke={SERIES[0]} />
        <YAxis yAxisId="r" orientation="right" {...axis} tickFormatter={axisFmt(right, records)} width={56} axisLine={false} stroke={SERIES[1]} />
        <Tooltip {...tip} formatter={(v: unknown, n: unknown) => [fmtFull(v), human(String(n))]} labelFormatter={(l: unknown) => xFmt(l)} cursor={{ fill: "rgb(var(--surface-2))" }} />
        <Legend wrapperStyle={{ fontSize: 12, color: "rgb(var(--muted))" }} formatter={(v: string) => `${human(v)} (${v === left ? "left" : "right"} axis)`} />
        <Bar yAxisId="l" dataKey={left} name={left} fill={SERIES[0]} radius={[4, 4, 0, 0]} animationDuration={500} />
        <Line yAxisId="r" dataKey={right} name={right} type="monotone" stroke={SERIES[1]} strokeWidth={2} dot={records.length <= 24 ? { r: 3, strokeWidth: 0, fill: SERIES[1] } : false} animationDuration={500} />
      </ComposedChart>
    );
  }
  if (type === "donut") {
    const y = ys[0];
    const slices = foldTop(records, x, y);
    return (
      <PieChart>
        <Tooltip {...tip} formatter={(v: unknown) => fmtFull(v)} />
        <Legend wrapperStyle={{ fontSize: 12 }} />
        <Pie data={slices} dataKey={y} nameKey={x} innerRadius="52%" outerRadius="82%" paddingAngle={1} stroke="rgb(var(--surface))" strokeWidth={2} animationDuration={500}>
          {slices.map((_, i) => <PieCell key={i} fill={SERIES[i % SERIES.length]} />)}
        </Pie>
      </PieChart>
    );
  }
  if (type === "scatter" || type === "bubble") {
    const { px, py, label } = pointAxes(a, x, ys);
    const size = type === "bubble" ? c.size ?? ys.find((y) => y !== px && y !== py) : undefined;
    const sizes = size ? records.map((r) => Number(r[size]) || 0) : [];
    return (
      <ScatterChart margin={{ top: 12, right: 24, left: 4, bottom: 20 }}>
        <CartesianGrid stroke="var(--chart-grid)" />
        <XAxis type="number" dataKey={px} name={human(px)} {...axis} tickFormatter={axisFmt(px, records)} label={{ value: human(px), position: "insideBottom", offset: -12, fill: "rgb(var(--muted))", fontSize: 12 }} />
        <YAxis type="number" dataKey={py} name={human(py)} {...axis} tickFormatter={axisFmt(py, records)} width={64}
          label={{ value: human(py), angle: -90, position: "insideLeft", fill: "rgb(var(--muted))", fontSize: 12 }} />
        {size ? <ZAxis type="number" dataKey={size} name={human(size)} range={[40, 900]} domain={[Math.min(...sizes), Math.max(...sizes)]} /> : <ZAxis range={[64, 64]} />}
        <Tooltip {...tip} cursor={{ strokeDasharray: "3 3" }}
          content={({ payload }) => {
            const r = payload?.[0]?.payload as Rec | undefined;
            if (!r) return null;
            return (
              <div style={tip.contentStyle} className="px-2.5 py-1.5">
                {label && <div style={tip.labelStyle}>{String(r[label] ?? "")}</div>}
                {[px, py, ...(size ? [size] : [])].map((k) => <div key={k} style={tip.itemStyle}>{human(k)}: {fmtFull(r[k])}</div>)}
              </div>
            );
          }} />
        <Scatter data={records} fill={SERIES[0]} fillOpacity={type === "bubble" ? 0.55 : 0.75} stroke="rgb(var(--surface))" strokeWidth={1}>
          {label && records.length <= 30 && <LabelList dataKey={label} position="top" fontSize={10} fill="rgb(var(--muted))" formatter={(v: unknown) => { const s = String(v ?? ""); return s.length > 16 ? `${s.slice(0, 15)}…` : s; }} />}
        </Scatter>
      </ScatterChart>
    );
  }
  if (type === "histogram") {
    const bins = histogram(records.map((r) => Number(r[x])));
    return (
      <BarChart data={bins} margin={{ top: 8, right: 16, left: 4, bottom: 24 }} barCategoryGap={1}>
        {grid}
        <XAxis dataKey="bin" {...axis} interval="preserveStartEnd" label={{ value: human(x), position: "insideBottom", offset: -16, fill: "rgb(var(--muted))", fontSize: 12 }} />
        <YAxis {...axis} allowDecimals={false} width={48} axisLine={false} />
        <Tooltip {...tip} formatter={(v: unknown) => [fmtFull(v), "rows"]} cursor={{ fill: "rgb(var(--surface-2))" }} />
        <Bar dataKey="count" fill={SERIES[0]} radius={[4, 4, 0, 0]} animationDuration={500} />
      </BarChart>
    );
  }
  const horizontal = type === "hbar";
  const stacked = type === "stacked_bar";
  return (
    <BarChart data={data} layout={horizontal ? "vertical" : "horizontal"} barCategoryGap="20%" barGap={2}
      margin={{ top: 8, right: 16, left: 4, bottom: !horizontal && many ? 56 : 4 }}>
      {horizontal ? <CartesianGrid stroke="var(--chart-grid)" horizontal={false} /> : grid}
      {horizontal ? (
        <>
          <XAxis type="number" {...axis} tickFormatter={fmtNum} />
          <YAxis type="category" dataKey={x} {...axis} interval={0} tick={<OneLineTick />}
            width={Math.min(200, Math.max(48, Math.max(...data.map((r) => Math.min(26, String(r[x] ?? "").length))) * 7 + 18))} />
        </>
      ) : (
        <>
          <XAxis dataKey={x} {...axis} interval={0} angle={many ? -35 : 0} textAnchor={many ? "end" : "middle"} tickFormatter={xFmt} height={many ? 70 : 30} />
          <YAxis {...axis} tickFormatter={fmtNum} width={64} axisLine={false} />
        </>
      )}
      {tooltip}
      {legend}
      {keys.map((k, i) => (
        <Bar key={k} dataKey={k} name={k} fill={SERIES[i]} stackId={stacked ? "s" : undefined} animationDuration={500}
          stroke={stacked ? "rgb(var(--surface))" : undefined} strokeWidth={stacked ? 1 : 0}
          radius={stacked && i < keys.length - 1 ? 0 : horizontal ? [0, 4, 4, 0] : [4, 4, 0, 0]} />
      ))}
    </BarChart>
  );
}

/** The plot area for any chart type: Recharts types inside a ResponsiveContainer, the rest drawn as plain DOM/SVG. */
export function ChartBody({ type, a, records }: { type: ChartType; a: Analysis; records: Rec[] }) {
  const c = a.chart!;
  const x = c.x ?? a.columns[0];
  if (type === "box") return <BoxPlot data={records} x={c.x && c.x !== (c.y ?? [])[0] ? c.x : undefined} ys={c.y ?? []} mode={c.box ?? "raw"} />;
  if (type === "map" && c.y?.[0]) {
    return <Suspense fallback={<div className="shimmer h-full rounded-lg bg-surface-2" />}><WorldMap data={records} x={x} y={c.y[0]} /></Suspense>;
  }
  if (DOM_TYPES.has(type)) return <Plot type={type} a={a} records={records} />;
  return <ResponsiveContainer width="100%" height="100%">{Plot({ type, a, records }) as ReactElement}</ResponsiveContainer>;
}

/** `table`: what to show when "Table only" is picked. Without it the page must already show the table below the chart. */
export function ChartView({ a, persist = true, table }: { a: Analysis; persist?: boolean; table?: ReactNode }) {
  const initial = normaliseType(a.chart?.type);
  const [type, setType] = useState<ChartType>(initial);
  const ref = useRef<HTMLDivElement>(null);
  const save = useSetChart(a);
  const toast = useToast();
  const records = useMemo(() => toRecords(a.columns, a.rows), [a.columns, a.rows]);
  if (!a.chart || !a.rows.length) return null;
  const alts = (a.chart.alternatives?.length ? a.chart.alternatives : [initial]).map(normaliseType);
  const name = (a.standalone_question || a.question).slice(0, 60).replace(/[^\w]+/g, "-").replace(/^-|-$/g, "") || "chart";

  const choose = (t: ChartType) => {
    setType(t);
    if (persist && t !== "table") save.mutate(t, { onError: (e) => toast({ tone: "danger", title: "Couldn't save the chart type", body: (e as Error).message }) });
  };
  const actions = (
    <div className="flex flex-wrap items-center gap-2">
      {alts.length > 1 && (
        <div role="radiogroup" aria-label="Chart type" className="inline-flex flex-wrap rounded-md border border-line bg-surface-2 p-0.5">
          {alts.map((t) => (
            <button key={t} type="button" role="radio" aria-checked={type === t} onClick={() => choose(t)} title={CHART_HINT[t]}
              className={cx("rounded px-2.5 py-1 text-xs font-medium transition-colors", type === t ? "bg-surface text-ink shadow-sm" : "text-muted hover:text-ink")}>
              {CHART_LABEL[t]}
            </button>
          ))}
        </div>
      )}
      <button type="button" className="rounded-md border border-line px-2 py-1 text-xs text-muted hover:bg-surface-2 hover:text-ink"
        onClick={() => download(`${name}.csv`, new Blob([toCsv(a.columns, a.rows)], { type: "text/csv;charset=utf-8" }))}>CSV</button>
      {!["metric", "heatmap", "box", "table"].includes(type) && (
        <button type="button" className="rounded-md border border-line px-2 py-1 text-xs text-muted hover:bg-surface-2 hover:text-ink"
          onClick={() => ref.current && exportPng(ref.current, name).catch((e: Error) => toast({ tone: "danger", title: "Export failed", body: e.message }))}>PNG</button>
      )}
    </div>
  );

  if (type === "metric") {
    const vals = a.chart.y ?? (a.chart.value ? [a.chart.value] : a.chart.values ?? a.columns.filter((_, i) => ["int", "float", "numeric"].includes(a.column_types[i])));
    return (
      <section aria-label="Key numbers" className="space-y-2">
        {alts.length > 1 && <div className="flex justify-end">{actions}</div>}
        <StaggeredList className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {vals.map((v) => <AnimatedCard key={v}><MetricCard label={human(v)} value={fmtFull(records[0][v])} /></AnimatedCard>)}
        </StaggeredList>
      </section>
    );
  }
  const ys = a.chart.y ?? [];
  const title = type === "table" ? "Result" : `${ys.map(human).join(", ")}${a.chart.x && type !== "histogram" ? ` by ${human(a.chart.x)}` : ""}${a.chart.series && type !== "donut" ? ` and ${human(a.chart.series)}` : ""}`;
  const groups = (col: string | undefined) => (col ? new Set(records.map((r) => r[col])).size : 1);
  const height = type === "hbar" ? Math.min(560, Math.max(260, records.length * 28 + 40))
    : type === "heatmap" ? Math.max(240, groups(a.chart.series) * 30 + 70)
    : type === "box" ? Math.min(600, Math.max(160, Math.min(20, groups(a.chart.box === "raw" ? a.chart.x : undefined) || records.length) * 32 + 50))
    : type === "map" ? 440 : ["treemap", "bubble", "pareto"].includes(type) ? 360 : 320;
  const why = type === initial ? a.chart.reason : `${CHART_LABEL[type]}: ${CHART_HINT[type].toLowerCase()}.`;
  return (
    <figure className="rounded-lg border border-line bg-surface shadow-sm">
      <figcaption className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3">
        <div className="min-w-0">
          <div className="text-sm font-semibold">{title}</div>
          {why && type !== "table" && (
            <div className="text-xs text-muted" data-testid="chart-reason">
              {why}
              {type === initial && a.chart.picked_by === "agent" && (
                <span className="ml-1.5 rounded border border-line px-1 py-px text-[10px] uppercase tracking-wide"
                  title={a.chart.rule_choice ? `The rules suggested ${CHART_LABEL[normaliseType(a.chart.rule_choice)]}` : undefined}>chart agent</span>
              )}
            </div>
          )}
          {a.truncated && <div className="text-xs text-muted">Showing the first {a.row_count} rows only (row limit reached)</div>}
        </div>
        {actions}
      </figcaption>
      {type === "table" ? (table ? <div className="h-[420px]" data-testid="chart-table">{table}</div>
        : <p className="px-4 py-6 text-sm text-muted">Chart hidden. The full result is in the table below.</p>) : (
        <div ref={ref} className="p-3" style={{ height }} data-chart-type={type}>
          <ChartBody type={type} a={a} records={records} />
        </div>
      )}
    </figure>
  );
}
