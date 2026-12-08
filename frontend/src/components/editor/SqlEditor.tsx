import { lazy, Suspense } from "react";
import { useUi } from "../../lib/store";

const MonacoEditor = lazy(async () => {
  await import("./monacoSetup");
  const m = await import("@monaco-editor/react");
  return { default: m.default };
});

function Plain({ value }: { value: string }) {
  return <pre className="h-full overflow-auto whitespace-pre-wrap p-4 font-mono text-[13px] leading-6 text-ink/90">{value}</pre>;
}

/** Monaco SQL editor (lazy). Line numbers, syntax highlighting, auto-indent, find; the text stays editable for copy/download. */
export function SqlEditor({ value, onChange, height = "100%", readOnly = false, ariaLabel = "SQL editor" }: {
  value: string; onChange?: (v: string) => void; height?: string | number; readOnly?: boolean; ariaLabel?: string;
}) {
  const fontSize = useUi((s) => s.editorFontSize);
  return (
    <Suspense fallback={<Plain value={value} />}>
      <MonacoEditor height={height} defaultLanguage="sql" language="sql" theme="queryverse" value={value} onChange={(v) => onChange?.(v ?? "")}
        loading={<Plain value={value} />}
        options={{
          readOnly, fontSize, fontFamily: "'JetBrains Mono Variable', 'JetBrains Mono', monospace", fontLigatures: true, lineHeight: 22,
          minimap: { enabled: false }, scrollBeyondLastLine: false, wordWrap: "on", automaticLayout: true, padding: { top: 14, bottom: 14 },
          renderLineHighlight: "line", smoothScrolling: true, cursorBlinking: "smooth", tabSize: 2, autoIndent: "full", formatOnPaste: false,
          ariaLabel, overviewRulerLanes: 0, scrollbar: { verticalScrollbarSize: 8, horizontalScrollbarSize: 8 },
        }} />
    </Suspense>
  );
}
