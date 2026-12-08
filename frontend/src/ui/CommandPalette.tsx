import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { CornerDownLeft, Database, MessageSquare, Search, Sparkles, type LucideIcon } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { cx } from "../shared";
import { useConversations, useDatasets } from "../hooks/queries";
import { useUi } from "../lib/store";
import { Kbd } from "./kit";
import { NAV } from "./nav";

interface Item { id: string; label: string; hint?: string; icon: LucideIcon; group: string; run: () => void }

/** Ctrl/⌘+K: jump to a page or a chat, or start a question in Query Studio. */
export function CommandPalette() {
  const open = useUi((s) => s.paletteOpen);
  const setOpen = useUi((s) => s.setPaletteOpen);
  const setPrefill = useUi((s) => s.setPrefill);
  const navigate = useNavigate();
  const convs = useConversations();
  const datasets = useDatasets();
  const setDataset = useUi((st) => st.setDataset);
  const [q, setQ] = useState("");
  const [idx, setIdx] = useState(0);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => { if (open) { setQ(""); setIdx(0); setTimeout(() => input.current?.focus(), 10); } }, [open]);

  const items = useMemo<Item[]>(() => {
    const go = (to: string) => () => { setOpen(false); navigate(to); };
    const needle = q.trim().toLowerCase();
    const pages: Item[] = NAV.map((n) => ({ id: n.to, label: n.label, hint: n.hint, icon: n.icon, group: "Pages", run: go(n.to) }));
    const chats: Item[] = (convs.data?.items ?? []).slice(0, 30).map((c) => ({
      id: `c-${c.id}`, label: c.title, hint: `${c.turns} message${c.turns === 1 ? "" : "s"}`, icon: MessageSquare, group: "Conversations", run: go(`/app/studio/${c.id}`),
    }));
    const sets: Item[] = (datasets.data ?? []).map((d) => ({
      id: `d-${d.id}`, label: `Switch to dataset: ${d.title}`, hint: `${d.tables} tables · ${d.description}`, icon: Database, group: "Datasets",
      run: () => { setDataset(d.id); setOpen(false); },
    }));
    const match = (i: Item) => !needle || i.label.toLowerCase().includes(needle) || (i.hint ?? "").toLowerCase().includes(needle);
    const out = [...pages.filter(match), ...sets.filter(match), ...chats.filter(match)];
    if (needle.length >= 3) {
      out.unshift({ id: "ask", label: `Ask: “${q.trim()}”`, hint: "Open in Query Studio (new chat)", icon: Sparkles, group: "Ask",
        run: () => { setPrefill(q.trim()); setOpen(false); navigate("/app/studio"); } });
    }
    return out;
  }, [q, convs.data, datasets.data, navigate, setOpen, setPrefill, setDataset]);

  useEffect(() => { if (idx >= items.length) setIdx(Math.max(0, items.length - 1)); }, [items.length, idx]);

  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setIdx((i) => Math.min(items.length - 1, i + 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setIdx((i) => Math.max(0, i - 1)); }
    else if (e.key === "Enter") { e.preventDefault(); items[idx]?.run(); }
    else if (e.key === "Escape") setOpen(false);
  };

  let lastGroup = "";
  return (
    <AnimatePresence>
      {open && (
        <motion.div className="fixed inset-0 z-[70] flex items-start justify-center bg-black/55 px-4 pt-[12vh] backdrop-blur-sm" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
          onMouseDown={(e) => { if (e.target === e.currentTarget) setOpen(false); }}>
          <motion.div role="dialog" aria-modal="true" aria-label="Command palette" initial={{ opacity: 0, y: -12, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -8, scale: 0.98 }} transition={{ duration: 0.2, ease: [0.22, 1, 0.36, 1] }}
            className="glass-strong w-full max-w-xl overflow-hidden rounded-2xl shadow-md">
            <div className="flex items-center gap-3 border-b hairline px-4">
              <Search className="h-4 w-4 text-faint" />
              <input ref={input} value={q} onChange={(e) => { setQ(e.target.value); setIdx(0); }} onKeyDown={onKey} placeholder="Search pages and chats, or type a question…"
                aria-label="Search pages and chats, or type a question" role="combobox" aria-expanded="true" aria-controls="palette-list"
                aria-activedescendant={items[idx] ? `pal-${items[idx].id}` : undefined}
                className="h-14 flex-1 bg-transparent text-[15px] text-ink outline-none placeholder:text-faint" />
              <Kbd>Esc</Kbd>
            </div>
            <ul id="palette-list" role="listbox" className="max-h-[50vh] overflow-y-auto p-2">
              {items.length === 0 && <li className="px-3 py-6 text-center text-sm text-muted">No matches.</li>}
              {items.map((it, i) => {
                const header = it.group !== lastGroup ? it.group : null;
                lastGroup = it.group;
                const Icon = it.icon;
                return (
                  <li key={it.id} role="presentation">
                    {header && <div className="px-3 pb-1 pt-2 text-2xs font-semibold uppercase tracking-[0.14em] text-faint">{header}</div>}
                    <div id={`pal-${it.id}`} role="option" aria-selected={i === idx} onMouseEnter={() => setIdx(i)} onClick={it.run}
                      className={cx("flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2.5", i === idx ? "bg-accent/15 text-ink" : "text-muted")}>
                      <Icon className={cx("h-4 w-4 shrink-0", i === idx && "text-accent")} />
                      <span className="min-w-0 flex-1"><span className="block truncate text-sm">{it.label}</span>{it.hint && <span className="block truncate text-2xs text-faint">{it.hint}</span>}</span>
                      {i === idx && <CornerDownLeft className="h-3.5 w-3.5 text-faint" />}
                    </div>
                  </li>
                );
              })}
            </ul>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
