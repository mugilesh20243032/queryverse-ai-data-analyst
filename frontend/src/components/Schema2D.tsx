import { useMemo, useState } from "react";
import { cx } from "../shared";
import { layout2d, type SchemaModel } from "../lib/schema";

const W = 1000, H = 620;

/** 2D schema map (SVG): the fallback for small screens, no WebGL, or 3D turned off. Same data and interactions as 3D. */
export function Schema2D({ model, selected, onSelect, highlight, compact = false }: {
  model: SchemaModel; selected?: string | null; onSelect?: (n: string | null) => void; highlight?: string; compact?: boolean;
}) {
  const pos = useMemo(() => layout2d(model, W, H), [model]);
  const [hover, setHover] = useState<string | null>(null);
  const q = (highlight ?? "").trim().toLowerCase();
  const focus = hover ?? selected ?? null;
  const touches = (n: string) => !focus || n === focus || model.edges.some((e) => (e.from === focus && e.to === n) || (e.to === focus && e.from === n));
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-full w-full" role="img" aria-label="Schema diagram: tables and foreign-key relationships"
      onClick={() => onSelect?.(null)}>
      <defs>
        <linearGradient id="edge2d" x1="0" x2="1"><stop offset="0" stopColor="#398BFF" /><stop offset="1" stopColor="#37D5F2" /></linearGradient>
      </defs>
      {model.edges.map((e, i) => {
        const a = pos[e.from], b = pos[e.to];
        if (!a || !b) return null;
        const lit = focus === e.from || focus === e.to;
        const mx = (a[0] + b[0]) / 2, my = Math.min(a[1], b[1]) - 60;
        return (
          <g key={i}>
            <path d={`M${a[0]},${a[1]} Q${mx},${my} ${b[0]},${b[1]}`} fill="none" stroke="url(#edge2d)" strokeWidth={lit ? 2.5 : 1.2}
              opacity={lit ? 1 : focus ? 0.15 : 0.5} className="flow-line" />
            {!compact && lit && <text x={mx} y={my + 22} textAnchor="middle" fontSize="11" fill="#37D5F2">{e.fromCol} → {e.to}.{e.toCol}</text>}
          </g>
        );
      })}
      {model.tables.map((t) => {
        const p = pos[t.name];
        if (!p) return null;
        const match = !q || t.name.toLowerCase().includes(q) || t.columns.some((c) => c.name.toLowerCase().includes(q));
        const on = selected === t.name || hover === t.name;
        const w = compact ? 150 : 176, h = compact ? 46 : 58;
        return (
          <g key={t.name} transform={`translate(${p[0] - w / 2},${p[1] - h / 2})`} className={cx("cursor-pointer transition-opacity duration-200")}
            opacity={!match || !touches(t.name) ? 0.28 : 1} tabIndex={0} role="button" aria-label={`${t.kind} ${t.name}, ${t.columns.length} columns`}
            onMouseEnter={() => setHover(t.name)} onMouseLeave={() => setHover(null)} onFocus={() => setHover(t.name)} onBlur={() => setHover(null)}
            onClick={(e) => { e.stopPropagation(); onSelect?.(t.name); }} onKeyDown={(e) => { if (e.key === "Enter") onSelect?.(t.name); }}>
            <rect width={w} height={h} rx="12" fill="#101827" stroke={on ? "#37D5F2" : t.kind === "view" ? "#9875FF" : "#2a3d5e"} strokeWidth={on ? 2 : 1} />
            <text x="14" y="24" fontSize="14" fontWeight="600" fill="#F1F5F9" fontFamily="'Space Grotesk Variable', sans-serif">{t.name}</text>
            <text x="14" y={compact ? 38 : 42} fontSize="11" fill="#64748B">{t.kind} · {t.columns.length} cols{t.approx_rows > 0 ? ` · ${t.approx_rows.toLocaleString()} rows` : ""}</text>
          </g>
        );
      })}
    </svg>
  );
}
