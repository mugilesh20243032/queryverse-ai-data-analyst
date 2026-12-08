import { create } from "zustand";
import { persist, createJSONStorage, type StateStorage } from "zustand/middleware";

/** Browser storage can be missing or throw (private mode, blocked site data): never let that break the app. */
const safeStorage: StateStorage = {
  getItem: (k) => { try { return localStorage.getItem(k); } catch { return null; } },
  setItem: (k, v) => { try { localStorage.setItem(k, v); } catch { /* ignore */ } },
  removeItem: (k) => { try { localStorage.removeItem(k); } catch { /* ignore */ } },
};

export type EffectsPref = "auto" | "full" | "reduced";

interface UiState {
  sidebarCollapsed: boolean;
  /** The dataset (workspace) new questions and the data pages use. */
  dataset: string;
  setDataset: (v: string) => void;
  effects: EffectsPref;           // auto = follow the OS reduced-motion setting
  threeD: boolean;                // allow WebGL scenes (still off when unsupported or on small screens)
  editorFontSize: number;
  pageSize: number;
  /** Favourite questions, kept on THIS device only (the backend has no favourites API). */
  favorites: Record<string, { question: string; savedAt: string }>;
  /** One-shot text to put in the Query Studio prompt (Duplicate / suggested prompts). Not persisted. */
  prefill: string | null;
  paletteOpen: boolean;
  setSidebarCollapsed: (v: boolean) => void;
  setEffects: (v: EffectsPref) => void;
  setThreeD: (v: boolean) => void;
  setEditorFontSize: (v: number) => void;
  setPageSize: (v: number) => void;
  toggleFavorite: (id: string, question: string) => void;
  clearFavorites: () => void;
  setPrefill: (v: string | null) => void;
  setPaletteOpen: (v: boolean) => void;
}

export const useUi = create<UiState>()(
  persist(
    (set) => ({
      sidebarCollapsed: false, dataset: "retail", setDataset: (v) => set({ dataset: v }), effects: "auto", threeD: true, editorFontSize: 13, pageSize: 25, favorites: {}, prefill: null,
      paletteOpen: false,
      setSidebarCollapsed: (v) => set({ sidebarCollapsed: v }),
      setEffects: (v) => set({ effects: v }),
      setThreeD: (v) => set({ threeD: v }),
      setEditorFontSize: (v) => set({ editorFontSize: Math.min(20, Math.max(11, v)) }),
      setPageSize: (v) => set({ pageSize: v }),
      toggleFavorite: (id, question) => set((s) => {
        const f = { ...s.favorites };
        if (f[id]) delete f[id];
        else f[id] = { question, savedAt: new Date().toISOString() };
        return { favorites: f };
      }),
      clearFavorites: () => set({ favorites: {} }),
      setPrefill: (v) => set({ prefill: v }),
      setPaletteOpen: (v) => set({ paletteOpen: v }),
    }),
    {
      name: "queryverse-ui", storage: createJSONStorage(() => safeStorage),
      partialize: (s) => ({ sidebarCollapsed: s.sidebarCollapsed, dataset: s.dataset, effects: s.effects, threeD: s.threeD, editorFontSize: s.editorFontSize,
        pageSize: s.pageSize, favorites: s.favorites }),
    },
  ),
);
