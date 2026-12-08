import type { ReactNode } from "react";
import { LogOut, Monitor, Sparkles, SquareTerminal, Star, User } from "lucide-react";
import { useAuth } from "../app/auth";
import { hasWebGL, useEffects } from "../lib/effects";
import { useUi, type EffectsPref } from "../lib/store";
import { Btn, GlassCard, PageHead, Segmented } from "../ui/kit";

function Setting({ title, hint, children }: { title: string; hint?: string; children: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-4 border-b border-line/40 py-3.5 last:border-0">
      <div className="min-w-0"><div className="text-sm font-medium">{title}</div>{hint && <div className="mt-0.5 max-w-md text-xs text-faint">{hint}</div>}</div>
      {children}
    </div>
  );
}

export default function Settings() {
  const { me, signOut } = useAuth();
  const ui = useUi();
  const { reduced, why3dOff } = useEffects();
  const favCount = Object.keys(ui.favorites).length;
  return (
    <div className="mx-auto max-w-3xl">
      <PageHead eyebrow="Settings" title="Preferences" description="Interface preferences are stored in this browser. Account and data settings live on the server." />
      <div className="space-y-4">
        <GlassCard title="Motion & 3D" icon={<Sparkles className="h-4 w-4" />}>
          <Setting title="Effects" hint={`Auto follows your system's reduced-motion setting${ui.effects === "auto" ? ` (currently ${reduced ? "reduced" : "full"})` : ""}. Reduced turns off continuous motion and blur.`}>
            <Segmented label="Effects" value={ui.effects} onChange={(v: EffectsPref) => ui.setEffects(v)}
              options={[{ value: "auto", label: "Auto" }, { value: "full", label: "Full" }, { value: "reduced", label: "Reduced" }]} />
          </Setting>
          <Setting title="3D scenes" hint={hasWebGL() ? (why3dOff && ui.threeD ? `${why3dOff}.` : "Landing universe, overview data universe and the 3D schema explorer. The 2D views are always available.") : "WebGL isn't available in this browser: 2D views are used."}>
            <Segmented label="3D scenes" value={ui.threeD ? "on" : "off"} onChange={(v) => ui.setThreeD(v === "on")} options={[{ value: "on", label: "On" }, { value: "off", label: "Off" }]} />
          </Setting>
        </GlassCard>
        <GlassCard title="Query Studio" icon={<SquareTerminal className="h-4 w-4" />}>
          <Setting title="Editor font size" hint="JetBrains Mono in the SQL editor.">
            <div className="flex items-center gap-2">
              <Btn size="sm" onClick={() => ui.setEditorFontSize(ui.editorFontSize - 1)} aria-label="Smaller">A−</Btn>
              <span className="w-10 text-center text-sm tabular-nums">{ui.editorFontSize}px</span>
              <Btn size="sm" onClick={() => ui.setEditorFontSize(ui.editorFontSize + 1)} aria-label="Larger">A+</Btn>
            </div>
          </Setting>
          <Setting title="Result rows per page">
            <Segmented label="Rows per page" value={String(ui.pageSize) as "25"} onChange={(v) => ui.setPageSize(Number(v))}
              options={(["10", "25", "50", "100"] as const).map((n) => ({ value: n as "25", label: n }))} />
          </Setting>
        </GlassCard>
        <GlassCard title="Saved on this device" icon={<Star className="h-4 w-4" />}>
          <Setting title="Favourite questions" hint="Kept in this browser only (the server has no favourites).">
            <Btn size="sm" variant="danger" disabled={!favCount} onClick={() => { if (window.confirm("Remove all favourites from this device?")) ui.clearFavorites(); }}>Clear {favCount || ""}</Btn>
          </Setting>
        </GlassCard>
        <GlassCard title="Account" icon={<User className="h-4 w-4" />}>
          <Setting title={me?.username ?? "…"} hint={`Role: ${me?.role ?? "…"} · sessions last 8 hours · writes are CSRF-protected`}>
            <Btn variant="danger" icon={<LogOut className="h-4 w-4" />} onClick={() => void signOut()}>Sign out</Btn>
          </Setting>
        </GlassCard>
        <p className="flex items-center gap-2 px-1 text-2xs text-faint"><Monitor className="h-3.5 w-3.5" />QUERYVERSE AI · midnight theme</p>
      </div>
    </div>
  );
}
