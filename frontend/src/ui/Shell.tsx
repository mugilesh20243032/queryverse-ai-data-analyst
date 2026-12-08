import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Bell, Check, ChevronDown, ChevronsLeft, ChevronsRight, Database, LogOut, Menu, Search, Settings as Cog, X } from "lucide-react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { cx } from "../shared";
import { useAuth } from "../app/auth";
import { useCurrentDataset, useDatasets, useHealth, useRecent } from "../hooks/queries";
import { useEffects } from "../lib/effects";
import { useUi } from "../lib/store";
import { CommandPalette } from "./CommandPalette";
import { IconBtn, Kbd, Logo, StatusDot, Tip } from "./kit";
import { NAV, navFor } from "./nav";

function useClickAway(open: boolean, close: () => void) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) close(); };
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") close(); };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("mousedown", onDown); document.removeEventListener("keydown", onKey); };
  }, [open, close]);
  return ref;
}

const pop = { initial: { opacity: 0, y: -6, scale: 0.98 }, animate: { opacity: 1, y: 0, scale: 1 }, exit: { opacity: 0, y: -4, scale: 0.98 }, transition: { duration: 0.16 } };

function Workspace({ collapsed }: { collapsed: boolean }) {
  const list = useDatasets();
  const current = useCurrentDataset();
  const setDataset = useUi((st) => st.setDataset);
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const ref = useClickAway(open, () => setOpen(false));
  const cur = list.data?.find((d) => d.id === current);
  const fmtRows = (n: number) => (n >= 1e6 ? `${(n / 1e6).toFixed(1)}M` : n >= 1e3 ? `${Math.round(n / 1e3)}k` : String(n));
  return (
    <div ref={ref} className="relative px-3">
      <button type="button" aria-haspopup="listbox" aria-expanded={open} aria-label={`Dataset: ${cur?.title ?? current}. Switch dataset`} onClick={() => setOpen(!open)}
        className={cx("ring-focus flex w-full items-center gap-2.5 rounded-lg border hairline bg-surface/60 p-2 text-left transition-colors hover:border-accent/30", collapsed && "justify-center")}>
        <span className="grid h-7 w-7 shrink-0 place-items-center rounded-md bg-gradient-to-br from-accent/30 to-violet/30 text-xs font-bold uppercase text-ink">{(cur?.title ?? current)[0]}</span>
        {!collapsed && (
          <>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-xs font-semibold">{cur?.title ?? current}</span>
              <span className="block truncate text-2xs text-faint">{cur ? `${cur.tables} tables · ${fmtRows(cur.rows)} rows` : "…"}</span>
            </span>
            <ChevronDown className="h-3.5 w-3.5 text-faint" />
          </>
        )}
      </button>
      <AnimatePresence>
        {open && (
          <motion.div {...pop} role="listbox" aria-label="Datasets" className="glass-strong absolute left-3 top-full z-50 mt-2 w-72 rounded-xl p-1.5 shadow-md">
            {(list.data ?? []).map((d) => (
              <button key={d.id} type="button" role="option" aria-selected={d.id === current}
                onClick={() => { setDataset(d.id); setOpen(false); qc.invalidateQueries({ queryKey: ["schema"] }); }}
                className={cx("flex w-full items-start gap-2.5 rounded-lg px-2.5 py-2 text-left text-sm hover:bg-surface-2/70", d.id === current && "bg-surface-2/70")}>
                <Database className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
                <span className="min-w-0 flex-1">
                  <span className="block font-medium">{d.title}</span>
                  <span className="block text-2xs text-faint">{d.tables} tables{d.views ? ` · ${d.views} views` : ""} · {fmtRows(d.rows)} rows · {d.relationships} FKs</span>
                </span>
                {d.id === current && <Check className="mt-0.5 h-4 w-4 text-ok" />}
              </button>
            ))}
            <p className="px-2.5 pb-1 pt-2 text-2xs leading-relaxed text-faint">Each dataset is its own read-only schema. A chat stays on the dataset it started with.</p>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function Sidebar({ mobileOpen, onClose }: { mobileOpen: boolean; onClose: () => void }) {
  const collapsedPref = useUi((s) => s.sidebarCollapsed);
  const setCollapsed = useUi((s) => s.setSidebarCollapsed);
  const { reduced, isMobile } = useEffects();
  const collapsed = collapsedPref && !isMobile;
  const { me, signOut } = useAuth();
  const { pathname } = useLocation();
  const active = navFor(pathname).to;

  return (
    <>
      <AnimatePresence>{mobileOpen && <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="fixed inset-0 z-30 bg-black/60 md:hidden" onClick={onClose} aria-hidden />}</AnimatePresence>
      <motion.aside aria-label="Main navigation"
        animate={{ width: collapsed ? 76 : 252 }} transition={reduced ? { duration: 0 } : { type: "spring", stiffness: 420, damping: 40 }}
        className={cx("fixed inset-y-0 left-0 z-40 flex flex-col border-r hairline bg-[#070b15]/95 backdrop-blur-xl md:sticky md:top-0 md:h-dvh",
          mobileOpen ? "translate-x-0" : "-translate-x-full md:translate-x-0", "transition-transform duration-300 md:transition-none")}>
        <div className={cx("flex h-16 items-center gap-2 px-4", collapsed && "justify-center px-0")}>
          <Link to="/" className="ring-focus rounded-lg" aria-label="QUERYVERSE AI home"><Logo withText={!collapsed} /></Link>
          <button type="button" className="ml-auto rounded-md p-1.5 text-muted hover:text-ink md:hidden" onClick={onClose} aria-label="Close navigation"><X className="h-4 w-4" /></button>
        </div>
        <Workspace collapsed={collapsed} />
        <nav className="mt-4 flex-1 space-y-0.5 overflow-y-auto px-3">
          {!collapsed && <div className="px-2 pb-1.5 text-2xs font-semibold uppercase tracking-[0.16em] text-faint">Workspace</div>}
          {NAV.map((n) => {
            const on = n.to === active;
            const Icon = n.icon;
            return (
              <span key={n.to} className="group/tip relative block">
                <NavLink to={n.to} end={n.to === "/app"} onClick={onClose} aria-current={on ? "page" : undefined}
                  className={cx("ring-focus relative flex h-10 items-center gap-3 rounded-lg px-2.5 text-[13px] font-medium transition-colors duration-150",
                    on ? "text-ink" : "text-muted hover:bg-surface/70 hover:text-ink", collapsed && "justify-center px-0")}>
                  {on && (
                    <motion.span layoutId="nav-active" transition={reduced ? { duration: 0 } : { type: "spring", stiffness: 520, damping: 42 }}
                      className="absolute inset-0 rounded-lg border border-accent/25 bg-gradient-to-r from-accent/[0.16] to-violet/[0.06]">
                      <span className="absolute left-0 top-1/2 h-5 w-[3px] -translate-y-1/2 rounded-r-full bg-gradient-to-b from-cyan to-accent" />
                    </motion.span>
                  )}
                  <Icon className={cx("relative h-[18px] w-[18px] shrink-0 transition-transform duration-200 group-hover/tip:scale-110", on && "text-accent")} strokeWidth={1.8} />
                  {!collapsed && <span className="relative truncate">{n.label}</span>}
                </NavLink>
                {collapsed && <Tip side="right">{n.label}</Tip>}
              </span>
            );
          })}
        </nav>
        <div className="border-t hairline p-3">
          <div className={cx("flex items-center gap-2.5 rounded-lg p-1.5", collapsed && "flex-col")}>
            <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-gradient-to-br from-accent to-violet text-xs font-bold uppercase text-accent-ink">{me?.username?.[0] ?? "?"}</span>
            {!collapsed && (
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-medium">{me?.username}</span>
                <span className="block text-2xs capitalize text-faint">{me?.role}</span>
              </span>
            )}
            <IconBtn label="Sign out" side={collapsed ? "right" : "top"} onClick={() => void signOut()}><LogOut className="h-4 w-4" /></IconBtn>
          </div>
          <button type="button" onClick={() => setCollapsed(!collapsedPref)} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="ring-focus mt-1 hidden w-full items-center justify-center gap-2 rounded-lg py-1.5 text-2xs text-faint transition-colors hover:text-ink md:flex">
            {collapsed ? <ChevronsRight className="h-4 w-4" /> : <><ChevronsLeft className="h-4 w-4" />Collapse</>}
          </button>
        </div>
      </motion.aside>
    </>
  );
}

const SEEN_KEY = "queryverse-notifications-seen";
function readSeen(): string { try { return localStorage.getItem(SEEN_KEY) ?? ""; } catch { return ""; } }

function Notifications() {
  const recent = useRecent(200);
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [seen, setSeen] = useState(readSeen);
  const ref = useClickAway(open, () => setOpen(false));
  const items = useMemo(() => (recent.data?.items ?? []).filter((a) => a.status !== "queued" && a.status !== "running").slice(0, 8), [recent.data]);
  const unread = items.filter((a) => a.created_at > seen).length;
  const markRead = () => {
    const latest = items[0]?.created_at ?? "";
    setSeen(latest);
    try { localStorage.setItem(SEEN_KEY, latest); } catch { /* ignore */ }
  };
  const label: Record<string, string> = { completed: "Answer ready", failed: "No confirmed answer", rejected_unsafe: "Request blocked", needs_clarification: "Needs clarification" };
  return (
    <div ref={ref} className="relative">
      <IconBtn label={unread ? `Notifications (${unread} new)` : "Notifications"} onClick={() => { setOpen(!open); if (!open) markRead(); }} active={open}>
        <Bell className="h-4 w-4" />
        {unread > 0 && <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-cyan ring-2 ring-bg" />}
      </IconBtn>
      <AnimatePresence>
        {open && (
          <motion.div {...pop} className="glass-strong absolute right-0 top-full z-50 mt-2 w-80 rounded-xl p-1.5 shadow-md">
            <div className="px-2.5 pb-1.5 pt-1 text-xs font-semibold">Recent analyses</div>
            {items.length ? items.map((a) => (
              <button key={a.id} type="button" onClick={() => { setOpen(false); navigate(a.conversation_id ? `/app/studio/${a.conversation_id}` : `/app/agents/${a.id}`); }}
                className="flex w-full items-start gap-2.5 rounded-lg px-2.5 py-2 text-left hover:bg-surface-2/70">
                <span className="mt-1.5"><StatusDot tone={a.status === "completed" ? "ok" : a.status === "failed" ? "danger" : "warn"} /></span>
                <span className="min-w-0 flex-1">
                  <span className="block text-2xs font-semibold uppercase tracking-wide text-faint">{label[a.status] ?? a.status}</span>
                  <span className="block truncate text-sm">{a.question}</span>
                </span>
                <span className="shrink-0 text-2xs text-faint">{new Date(a.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</span>
              </button>
            )) : <p className="px-2.5 py-4 text-sm text-muted">Nothing yet. Answers you ask for show up here.</p>}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function DbStatus() {
  const h = useHealth();
  const tone = h.isLoading ? "idle" : h.data?.ok ? "ok" : "danger";
  const text = h.isLoading ? "Checking…" : h.data?.ok ? "PostgreSQL · connected" : h.data ? (h.data.dataset_loaded ? "Database down" : "Dataset not loaded") : "API unreachable";
  return (
    <Link to="/app/databases" className="ring-focus hidden items-center gap-2 rounded-full border hairline bg-surface/60 px-3 py-1.5 text-xs text-muted transition-colors hover:text-ink lg:inline-flex" title="Database status (live, every 30 s)">
      <StatusDot tone={tone} />{text}
    </Link>
  );
}

function Profile() {
  const { me, signOut } = useAuth();
  const [open, setOpen] = useState(false);
  const ref = useClickAway(open, () => setOpen(false));
  return (
    <div ref={ref} className="relative">
      <button type="button" aria-haspopup="menu" aria-expanded={open} aria-label="Account menu" onClick={() => setOpen(!open)}
        className="ring-focus grid h-9 w-9 place-items-center rounded-full bg-gradient-to-br from-accent to-violet text-xs font-bold uppercase text-accent-ink transition-transform hover:scale-105">
        {me?.username?.[0] ?? "?"}
      </button>
      <AnimatePresence>
        {open && (
          <motion.div {...pop} role="menu" className="glass-strong absolute right-0 top-full z-50 mt-2 w-56 rounded-xl p-1.5 shadow-md">
            <div className="px-2.5 py-2"><div className="text-sm font-semibold">{me?.username}</div><div className="text-2xs capitalize text-faint">{me?.role} · session cookie, 8 h</div></div>
            <Link role="menuitem" to="/app/settings" onClick={() => setOpen(false)} className="flex items-center gap-2 rounded-lg px-2.5 py-2 text-sm hover:bg-surface-2/70"><Cog className="h-4 w-4 text-muted" />Settings</Link>
            <button role="menuitem" type="button" onClick={() => void signOut()} className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-sm text-danger hover:bg-danger/10"><LogOut className="h-4 w-4" />Sign out</button>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function Topbar({ onMenu, crumbs }: { onMenu: () => void; crumbs: ReactNode }) {
  const setPalette = useUi((s) => s.setPaletteOpen);
  return (
    <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b hairline bg-bg/75 px-4 backdrop-blur-xl sm:px-6">
      <button type="button" className="rounded-md p-2 text-muted hover:text-ink md:hidden" onClick={onMenu} aria-label="Open navigation"><Menu className="h-5 w-5" /></button>
      <nav aria-label="Breadcrumb" className="min-w-0 flex-1">{crumbs}</nav>
      <button type="button" onClick={() => setPalette(true)} aria-label="Search and commands"
        className="ring-focus hidden h-9 w-64 items-center gap-2 rounded-lg border hairline bg-surface/60 px-3 text-sm text-faint transition-colors hover:border-accent/30 hover:text-muted sm:flex">
        <Search className="h-4 w-4" /><span className="flex-1 text-left">Search or ask…</span><Kbd>Ctrl K</Kbd>
      </button>
      <span className="sm:hidden"><IconBtn label="Search and commands" onClick={() => setPalette(true)}><Search className="h-4 w-4" /></IconBtn></span>
      <DbStatus />
      <Notifications />
      <Profile />
    </header>
  );
}

function CurrentDatasetName() {
  const list = useDatasets();
  const cur = useCurrentDataset();
  return <>{list.data?.find((d) => d.id === cur)?.title ?? cur}</>;
}

export function AppShell({ children }: { children: ReactNode }) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const { pathname } = useLocation();
  const current = navFor(pathname);
  const setPalette = useUi((s) => s.setPaletteOpen);
  useEffects();   // applies the effects level to <html>

  useEffect(() => setMobileOpen(false), [pathname]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setPalette(true); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [setPalette]);

  const crumbs = (
    <ol className="flex min-w-0 items-center gap-2 text-sm">
      <li className="hidden text-faint sm:block"><CurrentDatasetName /></li>
      <li aria-hidden className="hidden text-faint sm:block">/</li>
      <li className="truncate font-medium text-ink" aria-current="page">{current.label}</li>
    </ol>
  );
  return (
    <div className="ambient flex min-h-dvh bg-bg">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-[60] focus:rounded focus:bg-surface focus:px-3 focus:py-2">Skip to content</a>
      <Sidebar mobileOpen={mobileOpen} onClose={() => setMobileOpen(false)} />
      <div className="relative z-10 flex min-w-0 flex-1 flex-col">
        <Topbar onMenu={() => setMobileOpen(true)} crumbs={crumbs} />
        <main id="main" className="min-w-0 flex-1 px-4 py-6 sm:px-6 lg:px-8">{children}</main>
      </div>
      <CommandPalette />
    </div>
  );
}
