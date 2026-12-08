"""Admin-uploaded datasets: store the files, import them in the background, register the new dataset without a restart."""
from __future__ import annotations

import asyncio
import shutil
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from fastapi import UploadFile
from sqlalchemy import select, update

from ..db.models import UserDataset
from ..db.session import session_scope
from ..shared.errors import AppError
from ..shared.logging import get_logger
from . import importer
from .workspaces import DatasetMeta

log = get_logger("uploads")
ALLOWED = (".csv", ".tsv", ".txt", ".xlsx", ".xlsm", ".sqlite", ".sqlite3", ".db")
_tasks: set[asyncio.Task] = set()


def meta(ud: UserDataset) -> DatasetMeta:
    summary = ud.summary or {}
    return DatasetMeta(
        id=ud.id, title=ud.title, description=ud.description or f"Uploaded {ud.source_kind} data.", source="Uploaded by an admin",
        license="Uploaded data (owner's terms)", citation="", period="", currency="",
        notes=(ud.notes or "").strip() or "- Column comments give the original column names. Join tables using the listed references.",
        examples=list(ud.examples or []),
        quality_notes=[f"Uploaded from: {', '.join(ud.files)}.", "Column types were inferred from the values; empty cells are NULL.",
                       f"Keys found: {len(summary.get('primary_keys', {}))} primary, {len(summary.get('foreign_keys', []))} foreign."])


async def ready() -> list[UserDataset]:
    async with session_scope() as s:
        return list((await s.execute(select(UserDataset).where(UserDataset.status == "ready").order_by(UserDataset.created_at))).scalars())


async def fail_interrupted() -> None:
    async with session_scope() as s:
        await s.execute(update(UserDataset).where(UserDataset.status == "importing")
                        .values(status="failed", error="Interrupted by a server restart. Upload again."))


def _dsns(settings) -> tuple[str, str]:
    dsn = settings.database_url.get_secret_value().replace("postgresql+psycopg://", "postgresql://")
    ro_role = urlparse(settings.readonly_database_url.get_secret_value()).username or "analyst_ro"
    return dsn, ro_role


async def start(app, *, title: str, description: str, notes: str, examples: list[str], files: list[UploadFile], user: str) -> UserDataset:
    if not files:
        raise AppError("validation_error", "Add at least one file.", 422)
    for f in files:
        if not (f.filename or "").lower().endswith(ALLOWED):
            raise AppError("validation_error", f"{f.filename}: unsupported type. Use CSV, TSV, Excel (.xlsx) or SQLite (.sqlite/.db).", 422)
    ds_id = importer.schema_id(title)
    if len(ds_id) < 3:
        raise AppError("validation_error", "Give the dataset a name with letters or digits.", 422)
    if ds_id in app.state.workspaces:
        raise AppError("conflict", f"A dataset named '{ds_id}' already exists. Pick another name or delete it first.", 409)
    async with session_scope() as s:
        existing = await s.get(UserDataset, ds_id)
        if existing and existing.status == "importing":
            raise AppError("conflict", "That dataset is still importing.", 409)
        if existing:
            await s.delete(existing)
            await s.flush()
        ud = UserDataset(id=ds_id, title=title.strip()[:120], description=description.strip()[:1000], notes=notes.strip()[:2000],
                         examples=[e.strip()[:300] for e in examples if e.strip()][:10], files=[f.filename or "file" for f in files],
                         status="importing", progress="Receiving files", created_by=user)
        s.add(ud)
    tmp = Path(tempfile.mkdtemp(prefix="upload-"))
    saved: list[tuple[str, Path]] = []
    def save() -> None:          # blocking file I/O off the event loop
        for i, f in enumerate(files):
            path = tmp / f"{i}{Path(f.filename or '').suffix.lower()}"
            with open(path, "wb") as out:
                shutil.copyfileobj(f.file, out, 1 << 20)
            saved.append((f.filename or path.name, path))

    try:
        await asyncio.to_thread(save)
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    task = asyncio.create_task(_run(app, ds_id, saved, tmp), name=f"import-{ds_id}")
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return ud


async def _set(ds_id: str, **values: Any) -> None:
    async with session_scope() as s:
        await s.execute(update(UserDataset).where(UserDataset.id == ds_id).values(**values))


async def _run(app, ds_id: str, files: list[tuple[str, Path]], tmp: Path) -> None:
    dsn, ro_role = _dsns(app.state.settings)
    loop = asyncio.get_running_loop()
    last = {"msg": ""}

    def progress(msg: str) -> None:     # called from the worker thread
        last["msg"] = msg
        asyncio.run_coroutine_threadsafe(_set(ds_id, progress=msg), loop)

    async with session_scope() as s:
        row = await s.get(UserDataset, ds_id)
        description = row.description if row else ""
    try:
        def work() -> tuple[dict[str, Any], str]:
            progress("Reading files")
            tables, kind = importer.read_files(files)
            return importer.write(dsn, ds_id, tables, ro_role=ro_role, description=description, progress=progress), kind

        summary, kind = await asyncio.to_thread(work)
        async with session_scope() as s:
            ud = await s.get(UserDataset, ds_id)
            if ud is None:
                return
            ud.status, ud.progress, ud.summary, ud.source_kind, ud.error = "ready", "Done", summary, kind, None
        async with session_scope() as s:
            ud = await s.get(UserDataset, ds_id)
            ws = await app.state.add_workspace(ds_id, meta(ud)) if ud else None
        if ws is None:
            await _set(ds_id, status="failed", error="The import produced no tables.")
        log.info("dataset_imported", dataset=ds_id, tables=len(summary["tables"]))
    except importer.ImportError_ as e:
        await _set(ds_id, status="failed", error=str(e), progress=last["msg"])
    except Exception as e:  # noqa: BLE001 - shown to the admin without internals
        log.warning("dataset_import_failed", dataset=ds_id, error_type=type(e).__name__)
        msg = str(getattr(getattr(e, "diag", None), "message_primary", "") or "") or f"Import failed ({type(e).__name__})."
        await _set(ds_id, status="failed", error=msg[:500], progress=last["msg"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


async def wait_idle(timeout_s: float = 120) -> None:
    if _tasks:
        await asyncio.wait_for(asyncio.gather(*list(_tasks), return_exceptions=True), timeout_s)


async def delete(app, ds_id: str) -> None:
    async with session_scope() as s:
        ud = await s.get(UserDataset, ds_id)
        if ud is None:
            raise AppError("not_found", "Only uploaded datasets can be deleted.", 404)
        if ud.status == "importing":
            raise AppError("conflict", "Wait for the import to finish.", 409)
        dsn, _ = _dsns(app.state.settings)
        if ds_id == app.state.default_dataset:
            raise AppError("conflict", "The default dataset can't be deleted.", 409)
        ws = app.state.workspaces.pop(ds_id, None)
        if ws:
            await ws.runner.wait_idle(timeout_s=30)
        await asyncio.to_thread(importer.drop, dsn, ds_id)
        await s.delete(ud)
