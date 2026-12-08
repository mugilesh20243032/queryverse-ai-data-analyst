import { Component, lazy, Suspense, type ReactNode } from "react";
import type { GraphProps } from "./SchemaGraph";
import type { MutableRefObject } from "react";

// Three.js, R3F and drei are only downloaded when a 3D view is actually shown.
const UniverseImpl = lazy(() => import("./Universe"));
const SchemaGraphImpl = lazy(() => import("./SchemaGraph"));

/** A WebGL context can still fail at runtime (GPU blocklist, lost context): show the 2D fallback instead of a blank page. */
class GlBoundary extends Component<{ fallback: ReactNode; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch(e: unknown) { console.warn("3D view failed, showing the 2D fallback", e); }
  render() { return this.state.failed ? this.props.fallback : this.props.children; }
}

export function SceneLoading({ label = "Loading 3D scene…" }: { label?: string }) {
  return (
    <div className="grid h-full w-full place-items-center">
      <div className="flex items-center gap-3 text-xs text-faint">
        <span className="h-4 w-4 animate-spin rounded-full border-2 border-accent/70 border-r-transparent" aria-hidden />{label}
      </div>
    </div>
  );
}

export function LazyUniverse({ scroll, reduced, fallback }: { scroll: MutableRefObject<number>; reduced: boolean; fallback: ReactNode }) {
  return (
    <GlBoundary fallback={fallback}>
      <Suspense fallback={<SceneLoading label="" />}><UniverseImpl scroll={scroll} reduced={reduced} /></Suspense>
    </GlBoundary>
  );
}

export function LazySchemaGraph(props: GraphProps & { fallback: ReactNode }) {
  const { fallback, ...rest } = props;
  return (
    <GlBoundary fallback={fallback}>
      <Suspense fallback={<SceneLoading />}><SchemaGraphImpl {...rest} /></Suspense>
    </GlBoundary>
  );
}
