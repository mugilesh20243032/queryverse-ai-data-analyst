import { useEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { Billboard, CameraControls, Edges, Float, Html, QuadraticBezierLine, RoundedBox } from "@react-three/drei";
import * as THREE from "three";
import type { SchemaModel } from "../lib/schema";

const CYAN = "#37D5F2";
const BLUE = "#398BFF";
const VIOLET = "#9875FF";
const fmt = (n: number) => (n <= 0 ? "n/a" : n >= 1e6 ? `${(n / 1e6).toFixed(1)}M` : n >= 1e3 ? `${(n / 1e3).toFixed(n >= 1e5 ? 0 : 1)}k` : String(n));

export interface GraphProps {
  model: SchemaModel;
  mode?: "full" | "compact";
  selected?: string | null;
  onSelect?: (name: string | null) => void;
  onHover?: (name: string | null) => void;
  /** Changing `focus.n` flies the camera to `focus.name` (or back to the overview when name is null). */
  focus?: { name: string | null; n: number };
  reduced?: boolean;
  highlight?: string;     // search text: matching tables glow
  showViews?: boolean;
}

type V3 = [number, number, number];
const panelH = (cols: number) => 0.85 + cols * 0.3;

function TablePanel({ name, model, pos, active, dim, mode, onSelect, onHover, onFocus, reduced }: {
  name: string; model: SchemaModel; pos: V3; active: boolean; dim: boolean; mode: "full" | "compact"; reduced: boolean;
  onSelect: (n: string) => void; onHover: (n: string | null) => void; onFocus: (n: string) => void;
}) {
  const t = model.tables.find((x) => x.name === name)!;
  const [hover, setHover] = useState(false);
  const lit = hover || active;
  const view = t.kind !== "table";
  const color = view ? VIOLET : BLUE;
  const events = {
    onPointerOver: (e: { stopPropagation: () => void }) => { e.stopPropagation(); setHover(true); onHover(name); document.body.style.cursor = "pointer"; },
    onPointerOut: () => { setHover(false); onHover(null); document.body.style.cursor = ""; },
    onClick: (e: { stopPropagation: () => void }) => { e.stopPropagation(); onSelect(name); },
    onDoubleClick: (e: { stopPropagation: () => void }) => { e.stopPropagation(); onFocus(name); },
  };
  if (mode === "compact") {
    const r = 0.35 + Math.min(1.1, Math.log10(Math.max(10, t.approx_rows)) * 0.16);
    return (
      <Float speed={reduced ? 0 : 1.4} floatIntensity={0.5} rotationIntensity={0}>
        <group position={pos}>
          <mesh {...events}>
            <sphereGeometry args={[r, 32, 32]} />
            <meshStandardMaterial color={lit ? CYAN : color} emissive={lit ? CYAN : color} emissiveIntensity={lit ? 1.1 : 0.55} transparent opacity={dim ? 0.25 : 0.9} />
          </mesh>
          <mesh scale={1.6}>
            <sphereGeometry args={[r, 24, 24]} />
            <meshBasicMaterial color={color} transparent opacity={lit ? 0.18 : 0.07} depthWrite={false} />
          </mesh>
          <Html center position={[0, r + 0.55, 0]} style={{ pointerEvents: "none" }} zIndexRange={[10, 0]}>
            <div style={{ whiteSpace: "nowrap", font: "600 12px 'Space Grotesk Variable', sans-serif", color: lit ? "#F1F5F9" : "#94A3B8", textShadow: "0 1px 8px #000",
              textAlign: "center", opacity: dim ? 0.35 : 1 }}>
              {name}<div style={{ font: "500 10px 'Inter Variable', sans-serif", color: "#64748B" }}>{t.kind} · {fmt(t.approx_rows)} rows</div>
            </div>
          </Html>
        </group>
      </Float>
    );
  }
  if (!lit) {
    // at rest every table is a small labelled block: with 20+ tables, full column panels would bury each other.
    return (
      <Float speed={reduced ? 0 : 1.1} floatIntensity={0.25} rotationIntensity={0}>
        <group position={pos}>
          <RoundedBox args={[2.6, 0.8, 0.3]} radius={0.12} smoothness={3} {...events}>
            <meshStandardMaterial color="#0f1a2e" emissive={color} emissiveIntensity={0.25} transparent opacity={dim ? 0.2 : 0.85} />
            <Edges color={color} threshold={20} />
          </RoundedBox>
          <Html center position={[0, 0, 0.2]} style={{ pointerEvents: "none" }} zIndexRange={[10, 0]}>
            <div style={{ whiteSpace: "nowrap", textAlign: "center", opacity: dim ? 0.3 : 1, textShadow: "0 1px 6px #000" }}>
              <div style={{ font: "600 12px 'JetBrains Mono Variable', monospace", color: "#e2e8f0" }}>{name}</div>
              <div style={{ font: "500 10px 'Inter Variable', sans-serif", color: view ? VIOLET : "#64748B" }}>{t.columns.length} cols{t.approx_rows > 0 ? ` · ${fmt(t.approx_rows)}` : ""}</div>
            </div>
          </Html>
        </group>
      </Float>
    );
  }
  const h = panelH(t.columns.length);
  return (
    <Float speed={reduced ? 0 : 1.1} floatIntensity={0.25} rotationIntensity={0}>
      <Billboard position={pos}>
        <RoundedBox args={[3.6, h, 0.08]} radius={0.06} smoothness={3} {...events}>
          <meshStandardMaterial color="#0f1a2e" emissive={lit ? CYAN : color} emissiveIntensity={lit ? 0.22 : 0.08} transparent opacity={dim ? 0.25 : 0.62} />
          <Edges color={lit ? CYAN : color} threshold={20} />
        </RoundedBox>
        <Html transform distanceFactor={5.6} position={[0, 0, 0.06]} style={{ pointerEvents: "none" }} zIndexRange={[10, 0]}>
          <div style={{ width: 252, opacity: dim ? 0.3 : 1, transition: "opacity .25s", font: "12px 'Inter Variable', sans-serif", color: "#cbd5e1" }}>
            <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", borderBottom: "1px solid rgba(148,163,184,.18)", paddingBottom: 6, marginBottom: 6 }}>
              <span style={{ font: "600 15px 'Space Grotesk Variable', sans-serif", color: lit ? "#F1F5F9" : "#dbe5f3" }}>{name}</span>
              <span style={{ fontSize: 10, color: view ? VIOLET : "#64748B", textTransform: "uppercase", letterSpacing: ".12em" }}>{t.kind} · {fmt(t.approx_rows)}</span>
            </div>
            {t.columns.map((c) => {
              const pk = model.pk[name]?.has(c.name);
              const fk = model.fk[name]?.get(c.name);
              return (
                <div key={c.name} style={{ display: "flex", gap: 6, alignItems: "center", lineHeight: "20px" }}>
                  <span style={{ width: 22, fontSize: 9, fontWeight: 700, color: pk ? "#FBBF24" : fk ? CYAN : "transparent" }}>{pk ? "PK" : fk ? "FK" : "·"}</span>
                  <span style={{ flex: 1, font: "12px 'JetBrains Mono Variable', monospace", color: "#e2e8f0", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{c.name}</span>
                  <span style={{ fontSize: 10, color: "#64748B" }}>{c.type.replace("timestamp without time zone", "timestamp").replace("character varying", "varchar")}</span>
                </div>
              );
            })}
          </div>
        </Html>
      </Billboard>
    </Float>
  );
}

function Link({ a, b, lit, reduced }: { a: V3; b: V3; lit: boolean; reduced: boolean }) {
  const ref = useRef<{ material: { dashOffset: number } } | null>(null);
  const mid = useMemo<V3>(() => [(a[0] + b[0]) / 2, Math.max(a[1], b[1]) + 1.6, (a[2] + b[2]) / 2], [a, b]);
  useFrame((_, dt) => { if (ref.current && !reduced) ref.current.material.dashOffset -= dt * (lit ? 1.6 : 0.6); });
  return (
    <QuadraticBezierLine ref={ref as never} start={a} end={b} mid={mid} color={lit ? CYAN : BLUE} lineWidth={lit ? 2.4 : 1.2}
      dashed dashScale={6} dashSize={0.5} gapSize={0.35} transparent opacity={lit ? 1 : 0.55} />
  );
}

function Starfield({ count = 900 }: { count?: number }) {
  const geo = useMemo(() => {
    const p = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) p.set([(Math.random() - 0.5) * 70, (Math.random() - 0.5) * 40, (Math.random() - 0.5) * 70], i * 3);
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(p, 3));
    return g;
  }, [count]);
  return <points geometry={geo}><pointsMaterial size={0.06} color="#5a7bb0" transparent opacity={0.7} depthWrite={false} /></points>;
}

function Scene({ model, mode = "full", selected, onSelect, onHover, focus, reduced = false, highlight, showViews = true }: GraphProps) {
  const controls = useRef<CameraControls>(null);
  const root = useRef<THREE.Group>(null);
  const [hovered, setHovered] = useState<string | null>(null);
  // frame the whole graph: camera distance from the layout's real bounding radius
  const shown = model.tables.filter((t) => showViews || t.kind === "table").map((t) => model.pos[t.name]).filter(Boolean);
  const radius = Math.max(6, ...shown.map((p) => Math.hypot(p[0], p[1] * 0.5, p[2])));
  const dist = radius * (mode === "compact" ? 1.7 : 1.9);
  const home: V3 = [0, dist * 0.45, dist * 0.9];
  useEffect(() => { const c = controls.current; if (c) void c.setLookAt(...home, 0, 0, 0, false); }, [radius]);   // eslint-disable-line react-hooks/exhaustive-deps
  const focusOn = (name: string | null) => {
    const c = controls.current;
    if (!c) return;
    if (!name) { void c.setLookAt(...home, 0, 0.5, 0, !reduced); return; }
    const p = model.pos[name];
    if (p) void c.setLookAt(p[0] + 1.2, p[1] + 1.2, p[2] + 6.2, p[0], p[1], p[2], !reduced);
  };
  useEffect(() => { if (focus) focusOn(focus.name); }, [focus?.n]);   // eslint-disable-line react-hooks/exhaustive-deps
  useFrame((_, dt) => { if (mode === "compact" && root.current && !reduced && !hovered) root.current.rotation.y += dt * 0.05; });

  const q = (highlight ?? "").trim().toLowerCase();
  const related = (n: string) => !!(selected || hovered) && model.edges.some((e) =>
    (e.from === (hovered ?? selected) && e.to === n) || (e.to === (hovered ?? selected) && e.from === n));
  return (
    <>
      <color attach="background" args={["#060a14"]} />
      <fog attach="fog" args={["#060a14", 26, 60]} />
      <ambientLight intensity={0.6} />
      <pointLight position={[0, 10, 6]} intensity={40} color="#9cc8ff" />
      <Starfield />
      <group ref={root}>
        {model.edges.map((e, i) => {
          const hiddenView = (n: string) => !showViews && model.tables.find((x) => x.name === n)?.kind !== "table";
          if (hiddenView(e.from) || hiddenView(e.to)) return null;
          const a = model.pos[e.from], b = model.pos[e.to];
          if (!a || !b) return null;
          const lit = [hovered, selected].some((n) => n && (n === e.from || n === e.to));
          return <Link key={i} a={a} b={b} lit={lit} reduced={reduced} />;
        })}
        {model.tables.filter((t) => showViews || t.kind === "table").map((t) => {
          const p = model.pos[t.name];
          if (!p) return null;
          const match = q ? t.name.toLowerCase().includes(q) || t.columns.some((c) => c.name.toLowerCase().includes(q)) : true;
          const focusSet = selected || hovered;
          const dim = (!!q && !match) || (!!focusSet && focusSet !== t.name && !related(t.name));
          return (
            <TablePanel key={t.name} name={t.name} model={model} pos={p} active={selected === t.name || (!!q && match)} dim={dim} mode={mode} reduced={reduced}
              onSelect={(n) => onSelect?.(n)} onHover={(n) => { setHovered(n); onHover?.(n); }} onFocus={(n) => { onSelect?.(n); focusOn(n); }} />
          );
        })}
      </group>
      <CameraControls ref={controls} makeDefault minDistance={4} maxDistance={50} smoothTime={reduced ? 0 : 0.6} draggingSmoothTime={0.15} />
    </>
  );
}

export default function SchemaGraph(props: GraphProps) {
  const home = props.mode === "compact" ? [0, 10, 26] : [0, 16, 34];
  return (
    <Canvas dpr={[1, 1.75]} camera={{ position: home as V3, fov: 45 }} gl={{ antialias: true, powerPreference: "high-performance" }}
      onPointerMissed={() => props.onSelect?.(null)} frameloop={props.reduced ? "demand" : "always"}>
      <Scene {...props} />
    </Canvas>
  );
}
