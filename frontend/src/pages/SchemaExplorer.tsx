import { useMemo, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowRight, Box, Crosshair, KeyRound, Link2, Search, Sparkles, Table2 } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { cx, ErrorState } from "../shared";
import { SchemaCards } from "../components/SchemaCards";
import { SchemaDiagram } from "../components/SchemaDiagram";
import { useSchema } from "../hooks/queries";
import { useEffects } from "../lib/effects";
import { buildModel, rowsLabel } from "../lib/schema";
import { useUi } from "../lib/store";
import { LazySchemaGraph } from "../three/Lazy";
import { Btn, Empty, IconBtn, PageHead, Segmented } from "../ui/kit";

export default function SchemaExplorer() {
  const schema = useSchema();
  const { threeD, reduced, why3dOff } = useEffects();
  const [mode, setMode] = useState<"diagram" | "3d" | "cards">("diagram");
  const [showViews, setShowViews] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const [focus, setFocus] = useState<{ name: string | null; n: number }>({ name: null, n: 0 });
  const [q, setQ] = useState("");
  const setPrefill = useUi((s) => s.setPrefill);
  const navigate = useNavigate();
  const model = useMemo(() => (schema.data ? buildModel(schema.data) : null), [schema.data]);
  const use3d = threeD && mode === "3d";
  const nViews = schema.data?.filter((x) => x.kind !== "table").length ?? 0;
  const t = schema.data?.find((x) => x.name === selected);
  const matches = useMemo(() => {
    const n = q.trim().toLowerCase();
    return (schema.data ?? []).filter((x) => !n || x.name.includes(n) || x.columns.some((c) => c.name.includes(n)));
  }, [q, schema.data]);
  const pick = (name: string) => { setSelected(name); setFocus((f) => ({ name, n: f.n + 1 })); };
  const out = model && t ? model.edges.filter((e) => e.from === t.name) : [];
  const inc = model && t ? model.edges.filter((e) => e.to === t.name) : [];

  if (schema.isError) return <ErrorState error={schema.error} onRetry={() => schema.refetch()} />;
  return (
    <div className="mx-auto max-w-[1600px]">
      <PageHead eyebrow="Schema Explorer" title="Your database, mapped" description="Tables of the live schema with their primary and foreign keys. Diagram: an ER diagram with lines between the key columns. 3D: the relationship graph in space. Cards: every table with all its columns."
        actions={<>
          {nViews > 0 && (
            <label className="flex items-center gap-2 text-xs text-muted">
              <input type="checkbox" className="accent-[#9875FF]" checked={showViews} onChange={(e) => setShowViews(e.target.checked)} />Show {nViews} view{nViews === 1 ? "" : "s"}
            </label>
          )}
          <Segmented label="View mode" value={mode === "3d" && !threeD ? "diagram" : mode} onChange={(v) => setMode(v)}
            options={[{ value: "diagram", label: "Diagram" }, ...(threeD ? [{ value: "3d" as const, label: "3D graph" }] : []), { value: "cards", label: "Cards" }]} />
          <Btn size="sm" icon={<Crosshair className="h-3.5 w-3.5" />} onClick={() => { setSelected(null); setFocus((f) => ({ name: null, n: f.n + 1 })); }}>Reset view</Btn>
        </>} />
      {!threeD && why3dOff && <p className="-mt-3 mb-3 text-xs text-faint">3D graph unavailable: {why3dOff}.</p>}
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_360px]">
        <div className="glass relative h-[min(72vh,760px)] min-h-[420px] overflow-hidden rounded-2xl">
          {!model ? <div className="shimmer h-full bg-surface/30" /> : use3d ? (
            <LazySchemaGraph model={model} selected={selected} onSelect={setSelected} focus={focus} reduced={reduced} highlight={q} showViews={showViews}
              fallback={<SchemaDiagram model={model} selected={selected} onSelect={setSelected} highlight={q} showViews={showViews} focus={focus} />} />
          ) : mode === "cards" ? <SchemaCards model={model} selected={selected} onSelect={setSelected} highlight={q} showViews={showViews} />
            : <SchemaDiagram model={model} selected={selected} onSelect={setSelected} highlight={q} showViews={showViews} focus={focus} />}
          <div className="absolute left-3 top-3 w-64 max-w-[calc(100%-1.5rem)]">
            <label className="relative block">
              <span className="sr-only">Search tables and columns</span>
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-faint" />
              <input value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && matches[0]) pick(matches[0].name); }}
                placeholder="Search tables & columns…" className="glass-strong ring-focus h-9 w-full rounded-lg pl-9 pr-3 text-sm text-ink placeholder:text-faint" />
            </label>
            {q && (
              <ul className="glass-strong mt-1.5 max-h-56 overflow-auto rounded-lg p-1 text-sm">
                {matches.length ? matches.map((m) => (
                  <li key={m.name}><button type="button" onClick={() => pick(m.name)} className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left hover:bg-surface-2/70">
                    {m.kind === "view" ? <Box className="h-3.5 w-3.5 text-violet" /> : <Table2 className="h-3.5 w-3.5 text-accent" />}{m.name}
                    <span className="ml-auto text-2xs text-faint">{m.columns.filter((c) => c.name.includes(q.trim().toLowerCase())).length || ""}</span></button></li>
                )) : <li className="px-2 py-1.5 text-muted">No matches.</li>}
              </ul>
            )}
          </div>
          <div className="pointer-events-none absolute right-3 top-4 hidden flex-wrap gap-3 rounded-lg bg-[#0b1220]/80 px-2.5 py-1.5 text-2xs text-faint lg:flex">
            <span className="flex items-center gap-1.5"><span className="h-2 w-2 rounded-sm bg-accent" />table</span>
            <span className="flex items-center gap-1.5"><span className="h-2 w-2 rounded-sm bg-violet" />view</span>
            <span className="flex items-center gap-1.5"><span className="h-px w-4 bg-cyan" />{model?.inferredEdges ? "relationship (inferred from column names)" : "foreign key"}</span>
            <span><b className="text-warn">PK</b>{model?.inferredPk ? " inferred" : " primary key"}</span>
          </div>
        </div>

        <aside aria-label="Schema inspector" className="glass flex h-[min(72vh,760px)] min-h-[420px] flex-col overflow-hidden rounded-2xl">
          <AnimatePresence mode="wait" initial={false}>
            {t && model ? (
              <motion.div key={t.name} initial={{ opacity: 0, x: 12 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -8 }} transition={{ duration: 0.22 }} className="flex min-h-0 flex-1 flex-col">
                <div className="border-b hairline p-4">
                  <div className="flex items-center gap-2">
                    <span className={cx("grid h-8 w-8 place-items-center rounded-lg", t.kind === "view" ? "bg-violet/15 text-violet" : "bg-accent/15 text-accent")}>{t.kind === "view" ? <Box className="h-4 w-4" /> : <Table2 className="h-4 w-4" />}</span>
                    <div className="min-w-0 flex-1"><h2 className="truncate font-display text-lg font-semibold">{t.name}</h2><div className="text-2xs uppercase tracking-wide text-faint">{t.kind} · {rowsLabel(t.approx_rows)}</div></div>
                    <IconBtn label="Fly to table" onClick={() => setFocus((f) => ({ name: t.name, n: f.n + 1 }))} disabled={mode === "cards"}><Crosshair className="h-4 w-4" /></IconBtn>
                  </div>
                  {t.description && <p className="mt-3 text-sm text-muted">{t.description}</p>}
                </div>
                <div className="min-h-0 flex-1 overflow-y-auto p-4">
                  <h3 className="mb-2 text-2xs font-semibold uppercase tracking-[0.14em] text-faint">Columns ({t.columns.length})</h3>
                  <ul className="space-y-1">
                    {t.columns.map((c) => {
                      const pk = model.pk[t.name]?.has(c.name);
                      const fk = model.fk[t.name]?.get(c.name);
                      return (
                        <li key={c.name} className="rounded-lg border border-transparent px-2 py-1.5 hover:border-line hover:bg-surface-2/40">
                          <div className="flex items-center gap-2">
                            {pk ? <KeyRound className="h-3.5 w-3.5 shrink-0 text-warn" aria-label="primary key (inferred)" /> : fk ? <Link2 className="h-3.5 w-3.5 shrink-0 text-cyan" aria-label="foreign key" /> : <span className="w-3.5" />}
                            <span className="min-w-0 flex-1 truncate font-mono text-[12.5px]">{c.name}</span>
                            <span className="text-2xs text-faint">{c.type.replace("timestamp without time zone", "timestamp")}{c.nullable ? "" : " · not null"}</span>
                          </div>
                          {(fk || c.description) && <div className="pl-[22px] text-2xs text-faint">{fk && <button type="button" className="text-cyan hover:underline" onClick={() => pick(fk.split(".")[0])}>→ {fk}</button>}{fk && model.inferredEdges ? " (inferred)" : ""}{fk && c.description ? " · " : ""}{c.description}</div>}
                        </li>
                      );
                    })}
                  </ul>
                  {(out.length > 0 || inc.length > 0) && (
                    <>
                      <h3 className="mb-2 mt-5 text-2xs font-semibold uppercase tracking-[0.14em] text-faint">Relationships</h3>
                      <ul className="space-y-1 text-sm">
                        {out.map((e, i) => <li key={`o${i}`}><button type="button" onClick={() => pick(e.to)} className="text-muted hover:text-ink"><span className="font-mono text-xs">{e.fromCol}</span> → <span className="text-cyan">{e.to}</span>.{e.toCol}</button></li>)}
                        {inc.map((e, i) => <li key={`i${i}`}><button type="button" onClick={() => pick(e.from)} className="text-muted hover:text-ink"><span className="text-cyan">{e.from}</span>.{e.fromCol} → <span className="font-mono text-xs">{e.toCol}</span></button></li>)}
                      </ul>
                    </>
                  )}
                </div>
                <div className="space-y-2 border-t hairline p-3">
                  <Btn className="w-full" variant="primary" icon={<Table2 className="h-4 w-4" />} onClick={() => navigate(`/app/data?table=${t.name}`)}>Preview data</Btn>
                  <Btn className="w-full" icon={<Sparkles className="h-4 w-4" />} onClick={() => { setPrefill(`What does the ${t.name} ${t.kind} contain? Show a few example rows.`); navigate("/app/studio"); }}>
                    Ask about {t.name}<ArrowRight className="h-4 w-4" />
                  </Btn>
                </div>
              </motion.div>
            ) : (
              <motion.div key="list" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="flex min-h-0 flex-1 flex-col">
                <div className="border-b hairline p-4"><h2 className="font-display text-lg font-semibold">Schema</h2><p className="text-xs text-faint">{schema.data?.length ?? "…"} objects · {model?.edges.length ?? "…"} relationships</p>
                  {model?.inferredEdges && <p className="mt-2 text-2xs leading-relaxed text-faint">The database didn't report foreign keys to this read-only connection, so relationships are inferred from matching key-column names.</p>}</div>
                <ul className="min-h-0 flex-1 space-y-1 overflow-y-auto p-3">
                  {schema.data ? schema.data.map((x) => (
                    <li key={x.name}>
                      <button type="button" onClick={() => pick(x.name)} className="ring-focus flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left transition-colors hover:bg-surface-2/60">
                        {x.kind === "view" ? <Box className="h-4 w-4 text-violet" /> : <Table2 className="h-4 w-4 text-accent" />}
                        <span className="min-w-0 flex-1"><span className="block text-sm font-medium">{x.name}</span><span className="block truncate text-2xs text-faint">{x.description}</span></span>
                        <span className="text-2xs tabular-nums text-faint">{x.columns.length} cols</span>
                      </button>
                    </li>
                  )) : <Empty title="Loading schema…" />}
                </ul>
              </motion.div>
            )}
          </AnimatePresence>
        </aside>
      </div>
    </div>
  );
}
