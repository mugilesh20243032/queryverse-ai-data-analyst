from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import AnalysisEvent


async def add(s: AsyncSession, analysis_id: str, type: str, node: str | None = None, status: str | None = None, **data: Any) -> None:
    s.add(AnalysisEvent(analysis_id=analysis_id, type=type, node=node, status=status, data=data))


async def after(s: AsyncSession, analysis_id: str, seq: int, limit: int = 200) -> list[dict]:
    rows = (await s.execute(select(AnalysisEvent).where(AnalysisEvent.analysis_id == analysis_id, AnalysisEvent.seq > seq)
                            .order_by(AnalysisEvent.seq).limit(limit))).scalars().all()
    return [{"seq": r.seq, "type": r.type, "node": r.node, "status": r.status, "at": r.created_at.isoformat(), **r.data} for r in rows]
