"""
Infrastructure endpoints – resource discovery and inventory queries.   (FR-01)
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from agents.discovery.discovery_agent import InfrastructureDiscoveryAgent
from app.core.deps import DBSession
from app.core.exceptions import ValidationError
from app.db.repository import InfrastructureResourceRepository
from app.schemas.common import ErrorResponse, PaginatedResponse
from app.schemas.infrastructure import (
    DiscoveryRunSummary,
    DiscoveryTriggerRequest,
    InfrastructureResourceRead,
    ResourceStatusEnum,
    ResourceTypeEnum,
)
from fastapi import APIRouter, Body, Query, status

router = APIRouter()


@router.get(
    "/",
    response_model=PaginatedResponse[InfrastructureResourceRead],
    summary="List all infrastructure resources",
    description=(
        "Return a paginated inventory of discovered infrastructure resources with optional "
        "filters for resource type, environment, and public exposure."
    ),
    responses={
        422: {"model": ErrorResponse, "description": "Invalid query filter parameters"},
    },
)
async def list_resources(
    db: DBSession,
    resource_type: Optional[ResourceTypeEnum] = Query(
        default=None,
        description="Filter resources by type (compute, storage, database, network, iam, container, other).",
    ),
    environment: Optional[str] = Query(
        default=None,
        description="Filter resources by environment tag or configuration value.",
    ),
    is_public: Optional[bool] = Query(
        default=None,
        description="Filter resources by public exposure flag.",
    ),
    limit: int = Query(default=50, ge=1, le=500, description="Maximum number of items to return."),
    offset: int = Query(default=0, ge=0, description="Number of items to skip."),
) -> PaginatedResponse[InfrastructureResourceRead]:
    """Return a filtered, paginated list of discovered infrastructure resources."""
    repo = InfrastructureResourceRepository(db)
    items, total = await repo.list_filtered(
        resource_type=resource_type.value if resource_type is not None else None,
        environment=environment,
        is_public=is_public,
        skip=offset,
        limit=limit,
    )
    serialized = [InfrastructureResourceRead.model_validate(item) for item in items]
    return PaginatedResponse.build(items=serialized, total=total, skip=offset, limit=limit)


@router.post(
    "/discover",
    response_model=DiscoveryRunSummary,
    status_code=status.HTTP_200_OK,
    summary="Trigger infrastructure discovery",
    description=(
        "Invoke the InfrastructureDiscoveryAgent using either an uploaded Terraform JSON state "
        "payload or the local simulated Terraform configuration, persisting discovered resources."
    ),
    responses={
        422: {"model": ErrorResponse, "description": "Malformed Terraform state payload"},
    },
)
async def trigger_discovery(
    db: DBSession,
    payload: Optional[DiscoveryTriggerRequest] = Body(default=None),
) -> DiscoveryRunSummary:
    """Trigger infrastructure discovery and return a summary of ingested resources."""
    request_data = payload or DiscoveryTriggerRequest()
    agent = InfrastructureDiscoveryAgent(db_session=db)
    try:
        discovered = await agent.discover(
            state_json=request_data.state_json,
            persist=request_data.persist,
        )
    except (ValueError, FileNotFoundError) as exc:
        raise ValidationError(str(exc)) from exc

    if request_data.persist:
        await db.commit()
        records = agent.last_persist_summary["records"]
        resources = [InfrastructureResourceRead.model_validate(record) for record in records]
        created_count = agent.last_persist_summary["created_count"]
        updated_count = agent.last_persist_summary["updated_count"]
    else:
        now = datetime.now(timezone.utc)
        resources = [
            InfrastructureResourceRead(
                id=item["id"],
                name=item["name"],
                resource_type=ResourceTypeEnum(item["type"]),
                provider=item["provider"],
                region=item.get("region"),
                configuration=item.get("configuration") or {},
                tags=item.get("tags") or {},
                status=ResourceStatusEnum(item.get("status") or "active"),
                discovered_at=now,
                updated_at=now,
            )
            for item in discovered
        ]
        created_count = 0
        updated_count = 0

    return DiscoveryRunSummary(
        discovered_count=len(discovered),
        created_count=created_count,
        updated_count=updated_count,
        resources=resources,
    )


@router.get(
    "/{resource_id}",
    response_model=InfrastructureResourceRead,
    summary="Get a single resource",
    description="Fetch a single discovered infrastructure resource by its unique identifier.",
    responses={
        404: {"model": ErrorResponse, "description": "Infrastructure resource not found"},
    },
)
async def get_resource(resource_id: str, db: DBSession) -> InfrastructureResourceRead:
    """Return details for a single infrastructure resource."""
    repo = InfrastructureResourceRepository(db)
    record = await repo.get_or_404(resource_id)
    return InfrastructureResourceRead.model_validate(record)
