import { useEffect, useMemo, useRef, useState } from "react";
import { motion } from "framer-motion";
import { BarChart3, Download, ImageDown, Maximize2, Minimize2 } from "lucide-react";
import { useNavigate, useParams } from "react-router-dom";
import { cx, ErrorState, useToast } from "../shared";
import { ChartBody, exportPng } from "../components/Chart";
import { useAnalysis, useRecent } from "../hooks/queries";
import { toCsv, toRecords } from "../lib/chartData";
import type { Analysis, ChartType } from "../types/api";
import { Btn, Empty, GlassCard, PageHead, Segmented } from "../ui/kit";

const NUM = new Set(["int", "float", "numeric"]);
const TYPES: { value: ChartType; label: string }[] = [
  { value: "bar", label: "Bar" }, { value: "hbar", label: "H-bar" }, { value: "line", label: "Line" }, { value: "area", label: "Area" },
  { value: "donut", label: "Pie" }, { value: "scatter", label: "Scatter" }, { value: "stacked_bar", label: "Stacked" },
  { value: "treemap", label: "Treemap" }, { value: "pareto", label: "Pareto" }, { value: "combo", label: "Bar + line" },
  { value: "bubble", label: "Bubble" }, { value: "box", label: "Box" }, { value: "map", label: "Map" },
];
const GEO = /(^|_)(country|countries|nation)(_name)?$/i;

function download(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function Builder({ a }: { a: Analysis }) {
  const toast = useToast();
  const nums = a.columns.filter((_, i) => NUM.has(a.column_types[i]));
  const dims = a.columns.filter((_, i) => !NUM.has(a.column_types[i]));
  const [type, setType] = useState<ChartType>("bar");
  const [x, setX] = useState(dims[0] ?? a.columns[0]);
  const [ys, setYs] = useState<string[]>(nums.slice(0, 1));
  const [series, setSeries] = useState<string>("");
  const [full, setFull] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const ch = a.chart;
    if (ch?.x) setX(ch.x);
    if (ch?.y?.length) setYs(ch.y.filter((c) => nums.includes(c)));
    if (ch?.series) setSeries(ch.series);
    if (ch?.type && TYPES.some((t) => t.value === ch.type)) setType(ch.type as ChartType);
  }, [a.id]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const on = () => setFull(document.fullscreenElement === box.current);
    document.addEventListener("fullscreenchange", on);
    return () => document.removeEventListener("fullscreenchange", on);
  }, []);

  const pointType = type === "scatter" || type === "bubble";
  const scatterX = pointType ? (NUM.has(a.column_types[a.columns.indexOf(x)]) ? x : nums[0]) : x;
  const problem = !ys.length ? "Pick at least one numeric measure." : type === "scatter" && nums.length < 2 ? "A scatter plot needs two numeric columns."
    : type === "bubble" && nums.length < 3 ? "A bubble chart needs three numeric columns (x, y and size)."
    : ["donut", "treemap", "pareto"].includes(type) && (ys.length > 1 || series) ? "This chart shows one measure without series."
    : type === "combo" && ys.length !== 2 ? "Bar + line needs exactly two measures (bar on the left axis, line on the right)."
    : type === "map" && !GEO.test(x) ? "A map needs a country column on the X axis."
    : (type === "stacked_bar" && !series && ys.length < 2) ? "Stacked bars need a series or several measures." : null;
  const configured = useMemo<Analysis>(() => {
    const py = ys.find((y) => y !== scatterX) ?? ys[0];
    const size = type === "bubble" ? nums.find((n) => n !== scatterX && n !== py) : undefined;
    return { ...a, chart: { type, x: scatterX, y: pointType ? [py] : ys, series: series || undefined, size, box: "raw", label: pointType ? dims[0] : undefined } };
  }, [a, type, scatterX, ys, series, pointType, nums, dims]);
  const records = useMemo(() => toRecords(a.columns, a.rows), [a.columns, a.rows]);
  const name = (a.standalone_question || a.question).slice(0, 50).replace(/[^\w]+/g, "-").replace(/^-|-$/g, "") || "chart";
  const sel = "ring-focus h-9 w-full rounded-lg border hairline bg-bg/60 px-2.5 text-sm text-ink";

  return (
    <div className="grid gap-4 xl:grid-cols-[300px_minmax(0,1fr)]">
      <GlassCard title="Chart configuration" icon={<BarChart3 className="h-4 w-4" />}>
        <div className="space-y-4 text-sm">
          <div><div className="mb-1.5 text-xs font-medium text-muted">Type</div>
            <div className="flex flex-wrap gap-1.5">{TYPES.map((t) => (
              <button key={t.value} type="button" aria-pressed={type === t.value} onClick={() => setType(t.value)}
                className={cx("ring-focus rounded-lg border px-2.5 py-1.5 text-xs transition-colors", type === t.value ? "border-accent/50 bg-accent/15 text-ink" : "hairline text-muted hover:text-ink")}>{t.label}</button>
            ))}</div></div>
          <label className="block"><span className="mb-1.5 block text-xs font-medium text-muted">{pointType ? "X (numeric)" : type === "box" ? "Group by" : "X axis / category"}</span>
            <select className={sel} value={x} onChange={(e) => setX(e.target.value)}>{a.columns.map((c) => <option key={c} value={c}>{c}</option>)}</select></label>
          <fieldset><legend className="mb-1.5 text-xs font-medium text-muted">Measures (numeric)</legend>
            {nums.length ? nums.map((c) => (
              <label key={c} className="flex items-center gap-2 py-0.5 text-sm"><input type="checkbox" className="accent-[#398BFF]" checked={ys.includes(c)}
                onChange={(e) => setYs(e.target.checked ? [...ys, c] : ys.filter((y) => y !== c))} />{c}</label>
            )) : <p className="text-xs text-faint">This result has no numeric columns.</p>}
          </fieldset>
          <label className="block"><span className="mb-1.5 block text-xs font-medium text-muted">Series (optional)</span>
            <select className={sel} value={series} onChange={(e) => setSeries(e.target.value)}>
              <option value="">None</option>{dims.filter((d) => d !== x).map((c) => <option key={c} value={c}>{c}</option>)}</select></label>
          <p className="text-2xs leading-relaxed text-faint">Built from the {a.row_count} real rows of this answer{a.truncated ? " (capped at the server's row limit)" : ""}. Nothing is aggregated or invented here.</p>
        </div>
      </GlassCard>
      <div ref={box} className={cx("glass flex flex-col overflow-hidden rounded-xl", full && "rounded-none bg-bg p-4")}>
        <header className="flex flex-wrap items-center gap-2 border-b hairline px-4 py-3">
          <h2 className="min-w-0 flex-1 truncate font-display text-[15px] font-semibold">{ys.join(", ").replaceAll("_", " ") || "—"}{x && !pointType ? ` by ${x.replaceAll("_", " ")}` : ""}</h2>
          <Btn size="sm" icon={<ImageDown className="h-3.5 w-3.5" />} disabled={!!problem || type === "box"}
            onClick={() => box.current && exportPng(box.current, name).catch((e: Error) => toast({ tone: "danger", title: "Export failed", body: e.message }))}>PNG</Btn>
          <Btn size="sm" icon={<Download className="h-3.5 w-3.5" />} onClick={() => download(`${name}.csv`, toCsv(a.columns, a.rows))}>CSV</Btn>
          <Btn size="sm" variant="ghost" icon={full ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
            onClick={() => (full ? document.exitFullscreen() : box.current?.requestFullscreen?.())?.catch?.(() => undefined)}>{full ? "Exit" : "Full screen"}</Btn>
        </header>
        <motion.div key={`${type}-${x}-${ys.join()}-${series}`} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35 }}
          className={cx("p-4", full ? "flex-1" : "h-[460px]")}>
          {problem ? <Empty title="Adjust the configuration">{problem}</Empty> : (
            <ChartBody type={type} a={configured} records={records} />
          )}
        </motion.div>
      </div>
    </div>
  );
}

export default function Analytics() {
  const { id } = useParams();
  const navigate = useNavigate();
  const recent = useRecent(200);
  const sources = (recent.data?.items ?? []).filter((x) => x.status === "completed" && x.row_count > 1);
  const current = id ?? sources[0]?.id ?? null;
  const a = useAnalysis(current);
  const [filter, setFilter] = useState<"all" | "multi">("multi");
  const listed = sources.filter((s) => filter === "all" || s.row_count > 2);
  return (
    <div className="mx-auto max-w-[1600px]">
      <PageHead eyebrow="Analytics Studio" title="Shape the answer" description="Pick any answered question and build the chart you need from its result: type, axes, measures, series. Export or go full screen." />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <label className="min-w-[260px] flex-1">
          <span className="sr-only">Data source</span>
          <select value={current ?? ""} onChange={(e) => navigate(`/app/analytics/${e.target.value}`)} disabled={!listed.length}
            className="ring-focus h-10 w-full rounded-lg border hairline bg-surface/70 px-3 text-sm text-ink">
            {!listed.length && <option>No answered questions with several rows yet</option>}
            {listed.map((s) => <option key={s.id} value={s.id}>{s.question} · {s.row_count} rows</option>)}
          </select>
        </label>
        <Segmented label="Sources" value={filter} onChange={setFilter} options={[{ value: "multi", label: "3+ rows" }, { value: "all", label: "All" }]} />
      </div>
      {a.isError ? <ErrorState error={a.error} onRetry={() => a.refetch()} />
        : !current ? <GlassCard><Empty icon={<BarChart3 className="h-5 w-5" />} title="Nothing to chart yet" action={<Btn variant="primary" onClick={() => navigate("/app/studio")}>Ask a question</Btn>}>Answers with several rows show up here as data sources.</Empty></GlassCard>
        : !a.data ? <div className="shimmer h-[520px] rounded-xl bg-surface/40" /> : <Builder key={a.data.id} a={a.data} />}
    </div>
  );
}
