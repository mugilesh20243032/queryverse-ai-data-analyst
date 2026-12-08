import { useEffect, useState } from "react";
import { useUi } from "./store";

let webgl: boolean | null = null;
/** Can this browser render WebGL? Checked once; jsdom and blocked GPUs answer false. */
export function hasWebGL(): boolean {
  if (webgl !== null) return webgl;
  try {
    const c = document.createElement("canvas");
    webgl = !!(window.WebGLRenderingContext && (c.getContext("webgl2") || c.getContext("webgl")));
  } catch {
    webgl = false;
  }
  return webgl;
}

function useMedia(query: string): boolean {
  const get = () => (typeof window !== "undefined" && typeof window.matchMedia === "function" ? window.matchMedia(query).matches : false);
  const [m, setM] = useState(get);
  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const mq = window.matchMedia(query);
    const on = () => setM(mq.matches);
    mq.addEventListener?.("change", on);
    return () => mq.removeEventListener?.("change", on);
  }, [query]);
  return m;
}

export interface Effects {
  reduced: boolean;          // fewer/shorter animations, no continuous motion
  threeD: boolean;           // render WebGL scenes
  why3dOff: string | null;   // shown next to the 2D fallback
  isMobile: boolean;
}

/** One place that decides how rich the experience is: OS reduced-motion, the in-app setting, WebGL support, screen size. */
export function useEffects(): Effects {
  const pref = useUi((s) => s.effects);
  const allow3d = useUi((s) => s.threeD);
  const osReduced = useMedia("(prefers-reduced-motion: reduce)");
  const isMobile = useMedia("(max-width: 767px)");
  const reduced = pref === "reduced" || (pref === "auto" && osReduced);
  useEffect(() => {
    document.documentElement.dataset.effects = reduced ? "reduced" : "full";
  }, [reduced]);
  const gl = hasWebGL();
  const why3dOff = !gl ? "WebGL isn't available in this browser" : !allow3d ? "3D is turned off in Settings" : isMobile ? "2D view on small screens" : null;
  return { reduced, threeD: !why3dOff, why3dOff, isMobile };
}
