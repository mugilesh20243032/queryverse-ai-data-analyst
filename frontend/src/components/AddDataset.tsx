import { useRef, useState, type DragEvent, type FormEvent } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, FileSpreadsheet, FileUp, Loader2, Trash2, UploadCloud, X, XCircle } from "lucide-react";
import { cx, errorMessage, useToast } from "../shared";
import { useUi } from "../lib/store";
import { api } from "../services/api";
import type { UserDataset } from "../types/api";
import { Btn, GlassCard, IconBtn } from "../ui/kit";

const ACCEPT = ".csv,.tsv,.txt,.xlsx,.xlsm,.sqlite,.sqlite3,.db";
const field = "ring-focus w-full rounded-lg border hairline bg-bg/60 px-3 py-2 text-sm text-ink placeholder:text-faint";
const fmtSize = (n: number) => (n >= 1e6 ? `${(n / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1e3))} kB`);

function UploadRow({ u, onUse }: { u: UserDataset; onUse: (id: string) => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const del = async () => {
    if (!window.confirm(`Delete the dataset "${u.title}" and all its tables? Chats about it stay in history.`)) return;
    setBusy(true);
    try {
      await api.deleteDataset(u.id);
      qc.invalidateQueries({ queryKey: ["uploads"] });
      qc.invalidateQueries({ queryKey: ["datasets"] });
    } catch (e) { toast({ tone: "danger", title: "Couldn't delete", body: errorMessage(e) }); } finally { setBusy(false); }
  };
  const tables = u.summary ? Object.keys(u.summary.tables).length : 0;
  const rows = u.summary ? Object.values(u.summary.tables).reduce((a, b) => a + b, 0) : 0;
  return (
    <li className="flex flex-wrap items-center gap-3 rounded-lg border hairline bg-bg/40 px-3 py-2.5 text-sm">
      {u.status === "ready" ? <CheckCircle2 className="h-4 w-4 text-ok" /> : u.status === "failed" ? <XCircle className="h-4 w-4 text-danger" /> : <Loader2 className="h-4 w-4 animate-spin text-cyan" />}
      <div className="min-w-0 flex-1">
        <div className="truncate font-medium">{u.title} <span className="font-mono text-2xs text-faint">{u.id}</span></div>
        <div className="truncate text-2xs text-faint">
          {u.status === "ready" ? `${tables} tables · ${rows.toLocaleString()} rows · ${Object.keys(u.summary?.primary_keys ?? {}).length} PKs · ${u.summary?.foreign_keys.length ?? 0} FKs · ${u.files.join(", ")}`
            : u.status === "failed" ? <span className="text-danger">{u.error}</span> : u.progress ?? "Importing…"}
        </div>
      </div>
      {u.status === "ready" && <Btn size="sm" onClick={() => onUse(u.id)}>Use</Btn>}
      {u.status !== "importing" && <IconBtn label={`Delete ${u.title}`} onClick={() => void del()} disabled={busy}><Trash2 className="h-4 w-4" /></IconBtn>}
    </li>
  );
}

/** Upload CSV / TSV / Excel / SQLite files as a new dataset: imported into its own read-only schema, keys detected. */
export function AddDataset() {
  const qc = useQueryClient();
  const toast = useToast();
  const setDataset = useUi((s) => s.setDataset);
  const input = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [notes, setNotes] = useState("");
  const [examples, setExamples] = useState("");
  const [drag, setDrag] = useState(false);
  const [sending, setSending] = useState(false);
  const list = useQuery({
    queryKey: ["uploads"], queryFn: api.uploads,
    refetchInterval: (q) => (q.state.data?.some((u) => u.status === "importing") ? 1500 : false),
  });
  const total = files.reduce((s, f) => s + f.size, 0);

  const addFiles = (fl: FileList | null) => {
    if (!fl) return;
    const next = [...files, ...Array.from(fl)].filter((f, i, a) => a.findIndex((x) => x.name === f.name) === i);
    setFiles(next);
    if (!title && next[0]) setTitle(next[0].name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " "));
  };
  const onDrop = (e: DragEvent) => { e.preventDefault(); setDrag(false); addFiles(e.dataTransfer.files); };

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!files.length || title.trim().length < 2) return;
    setSending(true);
    const form = new FormData();
    form.set("title", title.trim());
    form.set("description", description);
    form.set("notes", notes);
    form.set("examples", examples);
    files.forEach((f) => form.append("files", f, f.name));
    try {
      const ud = await api.uploadDataset(form);
      toast({ tone: "info", title: "Import started", body: `${ud.title}: you can keep working; it appears in the dataset list when ready.` });
      setFiles([]); setTitle(""); setDescription(""); setNotes(""); setExamples("");
      await qc.invalidateQueries({ queryKey: ["uploads"] });
      const poll = async () => {
        const u = await api.upload(ud.id).catch(() => null);
        if (!u || u.status === "importing") { setTimeout(poll, 1500); return; }
        qc.invalidateQueries({ queryKey: ["uploads"] });
        qc.invalidateQueries({ queryKey: ["datasets"] });
        toast(u.status === "ready" ? { tone: "ok", title: `${u.title} is ready`, body: `${Object.keys(u.summary?.tables ?? {}).length} tables imported.` }
          : { tone: "danger", title: `${u.title} failed`, body: u.error ?? "" });
      };
      setTimeout(poll, 1200);
    } catch (err) {
      toast({ tone: "danger", title: "Upload failed", body: errorMessage(err) });
    } finally { setSending(false); }
  }

  return (
    <GlassCard title="Add your own dataset" icon={<UploadCloud className="h-4 w-4" />} eyebrow="CSV · TSV · Excel · SQLite">
      <form onSubmit={submit} className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div>
          <div role="button" tabIndex={0} aria-label="Choose files to upload" onClick={() => input.current?.click()}
            onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") input.current?.click(); }}
            onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)} onDrop={onDrop}
            className={cx("ring-focus flex min-h-[150px] cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed p-5 text-center transition-colors",
              drag ? "border-accent bg-accent/10" : "border-line hover:border-accent/50 hover:bg-surface-2/30")}>
            <FileUp className="h-7 w-7 text-accent" />
            <p className="mt-2 text-sm font-medium">Drop files here or click to choose</p>
            <p className="mt-1 text-2xs text-faint">Each CSV/TSV file or Excel sheet becomes a table; a SQLite file brings all its tables and keys. Up to 200 MB.</p>
            <input ref={input} type="file" multiple accept={ACCEPT} className="hidden" aria-label="Files" onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }} />
          </div>
          <AnimatePresence initial={false}>
            {files.length > 0 && (
              <motion.ul initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }} className="mt-3 space-y-1.5" aria-label="Selected files">
                {files.map((f) => (
                  <li key={f.name} className="flex items-center gap-2 rounded-lg bg-bg/50 px-3 py-1.5 text-xs">
                    <FileSpreadsheet className="h-4 w-4 text-cyan" /><span className="min-w-0 flex-1 truncate">{f.name}</span><span className="text-faint">{fmtSize(f.size)}</span>
                    <button type="button" aria-label={`Remove ${f.name}`} onClick={() => setFiles(files.filter((x) => x !== f))} className="text-faint hover:text-danger"><X className="h-3.5 w-3.5" /></button>
                  </li>
                ))}
                <li className="px-1 text-2xs text-faint">{files.length} file{files.length === 1 ? "" : "s"} · {fmtSize(total)}</li>
              </motion.ul>
            )}
          </AnimatePresence>
        </div>
        <div className="space-y-3">
          <label className="block text-xs font-medium text-muted">Dataset name
            <input className={cx(field, "mt-1")} value={title} onChange={(e) => setTitle(e.target.value)} maxLength={120} required placeholder="e.g. Sales 2024" />
          </label>
          <label className="block text-xs font-medium text-muted">What is this data about?
            <textarea className={cx(field, "mt-1")} rows={2} value={description} onChange={(e) => setDescription(e.target.value)} maxLength={1000} placeholder="One or two sentences; shown in the dataset list." />
          </label>
          <label className="block text-xs font-medium text-muted">Notes for the agent <span className="font-normal text-faint">(optional)</span>
            <textarea className={cx(field, "mt-1")} rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={2000}
              placeholder="e.g. Revenue = quantity * price. Dates are in UTC. status 'C' means cancelled." />
          </label>
          <label className="block text-xs font-medium text-muted">Example questions <span className="font-normal text-faint">(one per line, optional)</span>
            <textarea className={cx(field, "mt-1")} rows={2} value={examples} onChange={(e) => setExamples(e.target.value)} maxLength={3000} placeholder="Top 10 customers by revenue" />
          </label>
          <div className="flex items-center gap-3">
            <Btn type="submit" variant="primary" loading={sending} disabled={!files.length || title.trim().length < 2} icon={<UploadCloud className="h-4 w-4" />}>Import dataset</Btn>
            <span className="text-2xs text-faint">Imported into its own schema, read-only for queries. Types and keys are detected from the data.</span>
          </div>
        </div>
      </form>
      {!!list.data?.length && (
        <div className="mt-5">
          <h3 className="mb-2 text-2xs font-semibold uppercase tracking-[0.14em] text-faint">Your uploads</h3>
          <ul className="space-y-1.5" aria-label="Uploaded datasets">{list.data.map((u) => <UploadRow key={u.id} u={u} onUse={setDataset} />)}</ul>
        </div>
      )}
    </GlassCard>
  );
}
