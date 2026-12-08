// Loaded only when the SQL editor is first shown. Bundles Monaco locally (no CDN: the app is self-hosted) with just the
// editor core and the SQL language, not all 80+ languages.
import * as monaco from "monaco-editor/esm/vs/editor/editor.api";
import "monaco-editor/esm/vs/basic-languages/sql/sql.contribution";
import "monaco-editor/esm/vs/editor/contrib/find/browser/findController";
import EditorWorker from "monaco-editor/esm/vs/editor/editor.worker?worker";
import { loader } from "@monaco-editor/react";

self.MonacoEnvironment = { getWorker: () => new EditorWorker() };

monaco.editor.defineTheme("queryverse", {
  base: "vs-dark",
  inherit: true,
  rules: [
    { token: "keyword", foreground: "7cb7ff", fontStyle: "bold" },
    { token: "keyword.sql", foreground: "7cb7ff", fontStyle: "bold" },
    { token: "operator.sql", foreground: "9875ff" },
    { token: "string", foreground: "5eead4" },
    { token: "string.sql", foreground: "5eead4" },
    { token: "number", foreground: "fbbf24" },
    { token: "comment", foreground: "64748b", fontStyle: "italic" },
    { token: "predefined.sql", foreground: "37d5f2" },
    { token: "identifier", foreground: "e2e8f0" },
  ],
  colors: {
    "editor.background": "#0a1120",
    "editor.foreground": "#e2e8f0",
    "editorLineNumber.foreground": "#334561",
    "editorLineNumber.activeForeground": "#94a3b8",
    "editor.lineHighlightBackground": "#101a2e",
    "editor.selectionBackground": "#398bff40",
    "editorCursor.foreground": "#37d5f2",
    "editorIndentGuide.background1": "#16233a",
    "editorWidget.background": "#101827",
    "editorWidget.border": "#24334d",
    "scrollbarSlider.background": "#94a3b822",
  },
});

loader.config({ monaco });
export { monaco };
