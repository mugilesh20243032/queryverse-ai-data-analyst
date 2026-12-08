import { useCallback, useEffect, useMemo, useRef, useState, type PointerEvent as RPointerEvent, type WheelEvent as RWheelEvent } from "react";
import { Maximize, Minus, Plus } from "lucide-react";
import { cx } from "../shared";
import { CARD_W, erdLayout, HEADER_H, ROW_H } from "../lib/layout";
import type { SchemaModel } from "../lib/schema";
import { IconBtn } from "../ui/kit";

const shortType = (t: string) => t.replace("timestamp without time zone", "timestamp").replace("timestamp with time zone", "timestamptz")
  .replace("character varying", "varchar").replace("double precision", "double").replace("USER-DEFINED", "enum");

/**
 * ER diagram: tables in columns (a referenced table sits left of the tables pointing at it), each card lists keys first,
 * relationship lines run between the exact foreign-key and key rows. Pan by dragging, zoom with the wheel or buttons.
 */
export function SchemaDiagram({ model, selected, onSelect, highlight, showViews, focus }: {
  model: SchemaModel; selected?: string | null; onSelect?: (n: string | null) => void; highlight?: string; showViews: boolean;
  focus?: { name: string | null; n: number };
}) {
  const g = useMemo(() => erdLayout(model, showViews), [model, showViews]);
  const box = useRef<HTMLDivElement>(null);
  const [view, setView] = useState({ x: 0, y: 0, k: 1 });
  const [hover, setHover] = useState<string | null>(null);
  const drag = useRef<{ x: number; y: number; vx: number; vy: number; moved: boolean } | null>(null);

  const fit = useCallback(() => {
    const el = box.current;
    if (!el) return;
    const { width, height } = el.getBoundingClientRect();
    const k = Math.min(1.15, Math.max(0.2, Math.min((width - 40) / g.width, (height - 60) / Math.max(1, g.height))));
    setView({ k, x: (width - g.width * k) / 2, y: Math.max(20, (height - g.height * k) / 2) });
  }, [g]);
  // open at a readable zoom: fit everything if that stays legible, otherwise start at 80% on the left (Fit shows it all)
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const { width, height } = el.getBoundingClientRect();
    const k = Math.min(1.15, (width - 40) / g.width, (height - 60) / Math.max(1, g.height));
    if (k >= 0.7) { fit(); return; }
    const kk = 0.8;
    setView({ k: kk, x: 24, y: Math.max(16, (height - g.height * kk) / 2) });
  }, [fit, g]);
  useEffect(() => {                                  // centre on a table (search / inspector "fly to")
    const b = focus?.name ? g.boxes[focus.name] : null;
    const el = box.current;
    if (!focus?.n) return;                           // only react to real "fly to" / "reset" requests, not the first render
    if (!b || !el) { if (!focus.name) fit(); return; }
    const { width, height } = el.getBoundingClientRect();
    const k = Math.max(view.k, 0.9);
    setView({ k, x: width / 2 - (b.x + b.w / 2) * k, y: height / 2 - (b.y + b.h / 2) * k });
  }, [focus?.n]);   // eslint-disable-line react-hooks/exhaustive-deps

  const zoomAt = (factor: number, cx0: number, cy0: number) => setView((v) => {
    const k = Math.min(2.5, Math.max(0.15, v.k * factor));
    return { k, x: cx0 - ((cx0 - v.x) * k) / v.k, y: cy0 - ((cy0 - v.y) * k) / v.k };
  });
  const onWheel = (e: RWheelEvent) => {
    const r = box.current!.getBoundingClientRect();
    zoomAt(e.deltaY < 0 ? 1.12 : 1 / 1.12, e.clientX - r.left, e.clientY - r.top);
  };
  const onDown = (e: RPointerEvent) => { drag.current = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y, moved: false }; };
  const onMove = (e: RPointerEvent) => {
    const d = drag.current;
    if (!d) return;
    const dx = e.clientX - d.x, dy = e.clientY - d.y;
    if (Math.abs(dx) + Math.abs(dy) > 3) d.moved = true;
    if (d.moved) setView((v) => ({ ...v, x: d.vx + dx, y: d.vy + dy }));
  };
  const onUp = () => { const moved = drag.current?.moved; drag.current = null; if (!moved) onSelect?.(null); };

  const q = (highlight ?? "").trim().toLowerCase();
  const focusName = hover ?? selected ?? null;
  const linked = (n: string) => !focusName || n === focusName || g.wires.some((w) => (w.from === focusName && w.to === n) || (w.to === focusName && w.from === n));
  const matches = (n: string) => {
    if (!q) return true;
    const t = model.tables.find((x) => x.name === n);
    return n.includes(q) || !!t?.columns.some((c) => c.name.includes(q));
  };

  return (
    <div ref={box} className="relative h-full w-full cursor-grab touch-none overflow-hidden active:cursor-grabbing"
      onWheel={onWheel} onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp} onPointerLeave={() => { drag.current = null; }}>
      <svg className="h-full w-full" role="img" aria-label="Entity-relationship diagram of the schema">
        <defs>
          <marker id="erd-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0,0 L10,5 L0,10 z" fill="#37D5F2" />
          </marker>
        </defs>
        <g transform={`translate(${view.x},${view.y}) scale(${view.k})`}>
          {g.wires.map((w, i) => {
            const lit = !!focusName && (w.from === focusName || w.to === focusName);
            return (
              <path key={i} d={w.d} fill="none" stroke={lit ? "#37D5F2" : "#3b5a8c"} strokeWidth={lit ? 2.2 : 1.3} markerEnd="url(#erd-arrow)"
                opacity={focusName ? (lit ? 1 : 0.12) : q ? 0.25 : 0.75} className={lit ? "flow-line" : undefined}>
                <title>{`${w.from}.${w.fromCol} → ${w.to}.${w.toCol}`}</title>
              </path>
            );
          })}
          {Object.values(g.boxes).map((b) => {
            const t = model.tables.find((x) => x.name === b.name)!;
            const pk = model.pk[b.name] ?? new Set<string>();
            const fk = model.fk[b.name] ?? new Map<string, string>();
            const on = selected === b.name;
            const view_ = t.kind !== "table";
            const dim = !matches(b.name) || !linked(b.name);
            return (
              <g key={b.name} transform={`translate(${b.x},${b.y})`} opacity={dim ? 0.22 : 1} className="transition-opacity duration-200"
                role="button" tabIndex={0} aria-label={`${t.kind} ${b.name}: ${t.columns.length} columns`}
                onPointerDown={(e) => e.stopPropagation()} onPointerUp={(e) => { e.stopPropagation(); onSelect?.(b.name); }}
                onMouseEnter={() => setHover(b.name)} onMouseLeave={() => setHover(null)} onFocus={() => setHover(b.name)} onBlur={() => setHover(null)}
                onKeyDown={(e) => { if (e.key === "Enter") onSelect?.(b.name); }} style={{ cursor: "pointer" }}>
                <rect width={b.w} height={b.h} rx="10" fill="#0e1729" stroke={on ? "#37D5F2" : view_ ? "#6a54c9" : "#2b4166"} strokeWidth={on ? 2 : 1} />
                <rect width={b.w} height={HEADER_H} rx="10" fill={view_ ? "#1d1838" : "#13223d"} />
                <rect y={HEADER_H - 10} width={b.w} height="10" fill={view_ ? "#1d1838" : "#13223d"} />
                <text x="12" y="22" fontSize="13.5" fontWeight="600" fill="#F1F5F9" fontFamily="'JetBrains Mono Variable', monospace">{b.name}</text>
                <text x={b.w - 12} y="22" fontSize="10" textAnchor="end" fill={view_ ? "#9875FF" : "#64748B"} letterSpacing="0.08em">
                  {view_ ? "VIEW" : t.approx_rows > 0 ? (t.approx_rows >= 1000 ? `${Math.round(t.approx_rows / 1000)}k rows` : `${t.approx_rows} rows`) : "TABLE"}
                </text>
                {b.shown.map((cname, i) => {
                  const c = t.columns.find((x) => x.name === cname)!;
                  const isPk = pk.has(cname), isFk = fk.has(cname);
                  const y = HEADER_H + i * ROW_H;
                  return (
                    <g key={cname} transform={`translate(0,${y})`}>
                      {i > 0 && <line x1="10" x2={b.w - 10} y1="0" y2="0" stroke="#1a2944" />}
                      <text x="12" y="14" fontSize="9" fontWeight="700" fill={isPk ? "#FBBF24" : "#37D5F2"}>{isPk ? "PK" : isFk ? "FK" : ""}</text>
                      <text x="34" y="14" fontSize="11.5" fill={isPk ? "#fde68a" : "#dbe5f3"} fontFamily="'JetBrains Mono Variable', monospace">
                        {cname.length > 22 ? `${cname.slice(0, 21)}…` : cname}
                      </text>
                      <text x={b.w - 12} y="14" fontSize="10" textAnchor="end" fill="#64748B">{shortType(c.type).slice(0, 12)}</text>
                    </g>
                  );
                })}
                {b.hidden > 0 && <text x="34" y={HEADER_H + b.shown.length * ROW_H + 14} fontSize="10.5" fill="#64748B">+{b.hidden} more columns</text>}
              </g>
            );
          })}
        </g>
      </svg>
      <div className="absolute bottom-3 right-3 flex items-center gap-1 rounded-lg border hairline bg-[#0b1220]/90 p-1" onPointerDown={(e) => e.stopPropagation()}>
        <IconBtn label="Zoom out" side="top" onClick={() => { const r = box.current!.getBoundingClientRect(); zoomAt(1 / 1.25, r.width / 2, r.height / 2); }}><Minus className="h-4 w-4" /></IconBtn>
        <span className="w-11 text-center text-2xs tabular-nums text-muted">{Math.round(view.k * 100)}%</span>
        <IconBtn label="Zoom in" side="top" onClick={() => { const r = box.current!.getBoundingClientRect(); zoomAt(1.25, r.width / 2, r.height / 2); }}><Plus className="h-4 w-4" /></IconBtn>
        <IconBtn label="Fit to screen" side="top" onClick={fit}><Maximize className="h-4 w-4" /></IconBtn>
      </div>
      <span className={cx("pointer-events-none absolute bottom-4 left-3 text-2xs text-faint")}>drag to pan · scroll to zoom · click a table · arrows point to the referenced key</span>
      <span className="sr-only">{`${Object.keys(g.boxes).length} tables, ${g.wires.length} relationships; card width ${CARD_W}`}</span>
    </div>
  );
}
