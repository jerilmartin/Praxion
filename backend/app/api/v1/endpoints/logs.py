"""
Activity log endpoints.   (FR-09, OBJ-6)
"""

from __future__ import annotations

from app.core.deps import DBSession
from app.models.policy import ActivityLog
from fastapi import APIRouter, Query
from sqlalchemy import select

router = APIRouter()


@router.get("/", summary="List agent activity logs")
async def list_logs(
    db: DBSession,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[dict]:
    rows = list(
        (await db.scalars(select(ActivityLog).order_by(ActivityLog.timestamp.desc()).limit(limit))).all()
    )
    return [
        {
            "id": r.id,
            "agent_id": r.agent_id,
            "action": r.action,
            "authorized": r.authorized,
            "execution_time_ms": r.execution_time_ms,
            "error": r.error,
            "timestamp": r.timestamp.isoformat() if r.timestamp else None,
        }
        for r in rows
    ]


@router.get("/agent/{agent_id}", summary="Logs for a specific agent")
async def logs_for_agent(agent_id: str, db: DBSession) -> list[dict]:
    rows = list(
        (
            await db.scalars(
                select(ActivityLog)
                .where(ActivityLog.agent_id == agent_id)
                .order_by(ActivityLog.timestamp.desc())
            )
        ).all()
    )
    return [
        {
            "id": r.id,
            "agent_id": r.agent_id,
            "action": r.action,
            "authorized": r.authorized,
            "execution_time_ms": r.execution_time_ms,
            "error": r.error,
            "timestamp": r.timestamp.isoformat() if r.timestamp else None,
        }
        for r in rows
    ]
