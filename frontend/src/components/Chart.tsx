import { useMemo, useRef, useState, type ReactElement, type ReactNode } from "react";
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell as PieCell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Scatter,
  ScatterChart, Tooltip, XAxis, YAxis, ZAxis,
} from "recharts";
import { AnimatedCard, MetricCard, StaggeredList, cx, useToast } from "../shared";
import { useSetChart } from "../hooks/queries";
import { fmtDate, fmtFull, fmtNum, heatmapGrid, histogram, MAX_SERIES, OTHER, pivot, toCsv, toRecords, type Rec } from "../lib/chartData";
import type { Analysis, ChartType } from "../types/api";

export const SERIES = Array.from({ length: MAX_SERIES }, (_, i) => `var(--series-${i + 1})`);
export const CHART_LABEL: Record<ChartType, string> = {
  metric: "Numbers", bar: "Bars", hbar: "Horizontal bars", line: "Line", area: "Area", donut: "Donut", stacked_bar: "Stacked bars",
  grouped_bar: "Grouped bars", heatmap: "Heatmap", scatter: "Scatter", histogram: "Histogram", table: "Table only",
};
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
  return (t as ChartType) ?? "table";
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
  const svg = root.querySelector("svg.recharts-surface") as SVGSVGElement | null;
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
  if (type === "scatter") {
    const y = ys[0];
    return (
      <ScatterChart margin={{ top: 8, right: 16, left: 4, bottom: 16 }}>
        <CartesianGrid stroke="var(--chart-grid)" />
        <XAxis type="number" dataKey={x} name={human(x)} {...axis} tickFormatter={fmtNum} label={{ value: human(x), position: "insideBottom", offset: -8, fill: "rgb(var(--muted))", fontSize: 12 }} />
        <YAxis type="number" dataKey={y} name={human(y)} {...axis} tickFormatter={fmtNum} width={64} />
        <ZAxis range={[64, 64]} />
        <Tooltip {...tip} formatter={(v: unknown) => fmtFull(v)} cursor={{ strokeDasharray: "3 3" }} />
        <Scatter data={records} fill={SERIES[0]} fillOpacity={0.75} stroke="rgb(var(--surface))" strokeWidth={1} />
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

export function ChartView({ a, persist = true }: { a: Analysis; persist?: boolean }) {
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
            <button key={t} type="button" role="radio" aria-checked={type === t} onClick={() => choose(t)}
              className={cx("rounded px-2.5 py-1 text-xs font-medium transition-colors", type === t ? "bg-surface text-ink shadow-sm" : "text-muted hover:text-ink")}>
              {CHART_LABEL[t]}
            </button>
          ))}
        </div>
      )}
      <button type="button" className="rounded-md border border-line px-2 py-1 text-xs text-muted hover:bg-surface-2 hover:text-ink"
        onClick={() => download(`${name}.csv`, new Blob([toCsv(a.columns, a.rows)], { type: "text/csv;charset=utf-8" }))}>CSV</button>
      {!["metric", "heatmap", "table"].includes(type) && (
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
  const height = type === "hbar" ? Math.min(560, Math.max(260, records.length * 28 + 40)) : type === "heatmap" ? Math.max(240, (new Set(records.map((r) => r[a.chart!.series!]))).size * 30 + 70) : 320;
  return (
    <figure className="rounded-lg border border-line bg-surface shadow-sm">
      <figcaption className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3">
        <div className="min-w-0">
          <div className="text-sm font-semibold">{title}</div>
          {a.truncated && <div className="text-xs text-muted">Showing the first {a.row_count} rows only (row limit reached)</div>}
        </div>
        {actions}
      </figcaption>
      {type === "table" ? <p className="px-4 py-6 text-sm text-muted">Chart hidden. The full result is in the table below.</p> : (
        <div ref={ref} className="p-3" style={{ height }} data-chart-type={type}>
          {type === "heatmap" ? <Plot type={type} a={a} records={records} /> : (
            <ResponsiveContainer width="100%" height="100%">{Plot({ type, a, records }) as ReactElement}</ResponsiveContainer>
          )}
        </div>
      )}
    </figure>
  );
}
