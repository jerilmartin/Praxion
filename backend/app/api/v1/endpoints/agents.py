"""
Agent management endpoints.   (FR-04)
"""

from __future__ import annotations

from app.core.deps import DBSession
from app.core.exceptions import ConflictError, NotFoundError
from app.models.agent import Agent, AgentStatus
from app.schemas.agent import AgentCreate, AgentRead
from fastapi import APIRouter, status
from sqlalchemy import select

router = APIRouter()

DEFAULT_AGENTS = [
    {
        "id": "agent-discovery-001",
        "name": "discovery-agent",
        "role": "discovery",
        "permissions": {"allowed_operations": ["discover_infrastructure", "read_terraform_state"]},
        "status": AgentStatus.ACTIVE,
    },
    {
        "id": "agent-security-001",
        "name": "security-agent",
        "role": "security",
        "permissions": {"allowed_operations": ["scan_infrastructure", "run_checkov", "run_trivy"]},
        "status": AgentStatus.ACTIVE,
    },
    {
        "id": "agent-remediation-001",
        "name": "remediation-agent",
        "role": "remediation",
        "permissions": {"allowed_operations": ["propose_remediation"], "requires_approval": True},
        "status": AgentStatus.ACTIVE,
    },
]


@router.get("/", response_model=list[AgentRead], summary="List registered agents")
async def list_agents(db: DBSession) -> list[AgentRead]:
    rows = list((await db.scalars(select(Agent).order_by(Agent.name))).all())
    if not rows:
        for item in DEFAULT_AGENTS:
            db.add(Agent(**item))
        await db.commit()
        rows = list((await db.scalars(select(Agent).order_by(Agent.name))).all())
    return [AgentRead.model_validate(row) for row in rows]


@router.post(
    "/",
    response_model=AgentRead,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new agent",
)
async def register_agent(payload: AgentCreate, db: DBSession) -> AgentRead:
    existing = await db.scalar(select(Agent).where(Agent.name == payload.name))
    if existing is not None:
        raise ConflictError(f"Agent '{payload.name}' already exists")
    record = Agent(
        name=payload.name,
        role=payload.role,
        permissions=payload.permissions,
        status=AgentStatus(payload.status.value),
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return AgentRead.model_validate(record)


@router.get("/{agent_id}", response_model=AgentRead, summary="Get agent details")
async def get_agent(agent_id: str, db: DBSession) -> AgentRead:
    record = await db.scalar(select(Agent).where(Agent.id == agent_id))
    if record is None:
        raise NotFoundError(f"Agent '{agent_id}' not found")
    return AgentRead.model_validate(record)


@router.patch("/{agent_id}/permissions", response_model=AgentRead, summary="Update agent permissions")
async def update_permissions(agent_id: str, permissions: dict, db: DBSession) -> AgentRead:
    record = await db.scalar(select(Agent).where(Agent.id == agent_id))
    if record is None:
        raise NotFoundError(f"Agent '{agent_id}' not found")
    record.permissions = permissions
    await db.commit()
    await db.refresh(record)
    return AgentRead.model_validate(record)
