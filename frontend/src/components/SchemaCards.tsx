import { Box, KeyRound, Link2, Table2 } from "lucide-react";
import { cx } from "../shared";
import type { SchemaModel } from "../lib/schema";

/** Every table as a readable card: all columns with types and PK/FK badges; foreign keys jump to the referenced card. */
export function SchemaCards({ model, selected, onSelect, highlight, showViews }: {
  model: SchemaModel; selected?: string | null; onSelect?: (n: string) => void; highlight?: string; showViews: boolean;
}) {
  const q = (highlight ?? "").trim().toLowerCase();
  const tables = model.tables.filter((t) => (showViews || t.kind === "table") &&
    (!q || t.name.includes(q) || t.columns.some((c) => c.name.includes(q))));
  const go = (name: string) => {
    onSelect?.(name);
    document.getElementById(`card-${name}`)?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  };
  return (
    <div className="h-full overflow-y-auto p-4 pt-16">
      <div className="grid gap-3 sm:grid-cols-2 2xl:grid-cols-3">
        {tables.map((t) => {
          const pk = model.pk[t.name] ?? new Set<string>();
          const fk = model.fk[t.name] ?? new Map<string, string>();
          const refBy = model.edges.filter((e) => e.to === t.name);
          return (
            <article id={`card-${t.name}`} key={t.name} onClick={() => onSelect?.(t.name)}
              className={cx("cursor-pointer rounded-xl border bg-[#0e1729] transition-colors", selected === t.name ? "border-cyan/60" : "hairline hover:border-accent/30")}>
              <header className="flex items-center gap-2 border-b hairline px-3 py-2.5">
                {t.kind === "view" ? <Box className="h-4 w-4 text-violet" /> : <Table2 className="h-4 w-4 text-accent" />}
                <h3 className="min-w-0 flex-1 truncate font-mono text-sm font-semibold">{t.name}</h3>
                <span className="text-2xs text-faint">{t.kind === "view" ? "view" : t.approx_rows > 0 ? `${t.approx_rows.toLocaleString()} rows` : "table"}</span>
              </header>
              {t.description && <p className="px-3 pt-2 text-xs text-muted">{t.description}</p>}
              <ul className="px-3 py-2 text-xs">
                {t.columns.map((c) => {
                  const target = fk.get(c.name);
                  const hit = q && c.name.includes(q);
                  return (
                    <li key={c.name} className={cx("flex items-center gap-2 border-b border-line/30 py-1 last:border-0", hit && "bg-accent/10")}>
                      <span className="w-4 shrink-0">{pk.has(c.name) ? <KeyRound className="h-3.5 w-3.5 text-warn" aria-label="primary key" /> : target ? <Link2 className="h-3.5 w-3.5 text-cyan" aria-label="foreign key" /> : null}</span>
                      <span className={cx("min-w-0 flex-1 truncate font-mono", pk.has(c.name) ? "text-warn" : "text-ink/90")} title={c.description ?? undefined}>{c.name}</span>
                      {target ? <button type="button" className="shrink-0 text-cyan hover:underline" onClick={(e) => { e.stopPropagation(); go(target.split(".")[0]); }}>→ {target}</button>
                        : <span className="shrink-0 text-faint">{c.type.replace("timestamp without time zone", "timestamp").replace("character varying", "varchar")}</span>}
                    </li>
                  );
                })}
              </ul>
              {refBy.length > 0 && (
                <footer className="border-t hairline px-3 py-2 text-2xs text-faint">
                  referenced by {refBy.map((e, i) => (
                    <span key={i}>{i > 0 && ", "}<button type="button" className="font-mono text-cyan hover:underline" onClick={(ev) => { ev.stopPropagation(); go(e.from); }}>{e.from}</button></span>
                  ))}
                </footer>
              )}
            </article>
          );
        })}
      </div>
      {!tables.length && <p className="p-8 text-center text-sm text-muted">No tables match.</p>}
    </div>
  );
}
