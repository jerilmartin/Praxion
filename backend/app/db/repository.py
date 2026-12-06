"""
Generic async repository (data-access layer).

Every service uses a Repository subclass instead of writing raw SQLAlchemy
queries directly in endpoints or agents. Keeps things DRY and testable.

Usage:
    class InfrastructureRepository(BaseRepository[InfrastructureResource]):
        model = InfrastructureResource

    repo = InfrastructureRepository(db)
    resources = await repo.list(skip=0, limit=50)
"""
from __future__ import annotations
from typing import Generic, TypeVar, Type, Optional, Any

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import Base

ModelT = TypeVar("ModelT", bound=Base)


class BaseRepository(Generic[ModelT]):
    """CRUD operations for a single SQLAlchemy model."""

    model: Type[ModelT]

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get(self, id: str) -> Optional[ModelT]:
        """Return a single record by primary key, or None."""
        result = await self.db.execute(select(self.model).where(self.model.id == id))
        return result.scalar_one_or_none()

    async def get_or_404(self, id: str) -> ModelT:
        """Return a record or raise NotFoundError."""
        from app.core.exceptions import NotFoundError
        obj = await self.get(id)
        if obj is None:
            raise NotFoundError(f"{self.model.__name__} '{id}' not found")
        return obj

    async def list(
        self,
        skip: int = 0,
        limit: int = 50,
        filters: Optional[list] = None,
    ) -> tuple[list[ModelT], int]:
        """
        Return (items, total_count) with optional SQLAlchemy filter clauses.

        Example:
            items, total = await repo.list(filters=[Model.status == "active"])
        """
        query = select(self.model)
        count_query = select(func.count()).select_from(self.model)
        if filters:
            for f in filters:
                query = query.where(f)
                count_query = count_query.where(f)

        total_result = await self.db.execute(count_query)
        total = total_result.scalar_one()

        result = await self.db.execute(query.offset(skip).limit(limit))
        items = list(result.scalars().all())
        return items, total

    async def create(self, obj: ModelT) -> ModelT:
        """Persist a new record and return it with DB-generated fields populated."""
        self.db.add(obj)
        await self.db.commit()
        await self.db.refresh(obj)
        return obj

    async def update(self, obj: ModelT, data: dict[str, Any]) -> ModelT:
        """Apply a dict of field updates to an existing record."""
        for key, value in data.items():
            setattr(obj, key, value)
        await self.db.commit()
        await self.db.refresh(obj)
        return obj

    async def delete(self, obj: ModelT) -> None:
        """Hard-delete a record."""
        await self.db.delete(obj)
        await self.db.commit()


class InfrastructureResourceRepository(BaseRepository):
    """Repository for InfrastructureResource persistence and idempotent upserts."""

    def __init__(self, db: AsyncSession):
        from app.models.infrastructure import InfrastructureResource

        self.model = InfrastructureResource
        super().__init__(db)

    async def upsert_many(
        self, resources: list[dict[str, Any]]
    ) -> tuple[list[Any], int, int]:
        """
        Idempotently insert or update discovered infrastructure resources.

        Returns:
            Tuple of (persisted_records, created_count, updated_count).
        """
        from app.models.infrastructure import InfrastructureResource, ResourceStatus, ResourceType

        persisted: list[InfrastructureResource] = []
        created_count = 0
        updated_count = 0

        for resource in resources:
            res_type = resource.get("resource_type") or resource.get("type") or "other"
            provider = resource.get("provider") or "simulated"
            status_val = resource.get("status") or "active"

            result = await self.db.execute(
                select(InfrastructureResource).where(
                    InfrastructureResource.name == resource["name"],
                    InfrastructureResource.provider == provider,
                )
            )
            record = result.scalar_one_or_none()
            values = {
                "resource_type": ResourceType(str(res_type).lower()),
                "region": resource.get("region"),
                "configuration": resource.get("configuration") or {},
                "tags": resource.get("tags") or {},
                "status": ResourceStatus(str(status_val).lower()),
            }
            if record is None:
                record = InfrastructureResource(
                    name=resource["name"],
                    provider=provider,
                    **values,
                )
                self.db.add(record)
                created_count += 1
            else:
                for key, value in values.items():
                    setattr(record, key, value)
                updated_count += 1
            persisted.append(record)

        await self.db.flush()
        for record in persisted:
            await self.db.refresh(record)
        return persisted, created_count, updated_count


class InfrastructureResourceRepository(BaseRepository):
    """Repository for InfrastructureResource queries and idempotent upserts."""

    def __init__(self, db: AsyncSession):
        from app.models.infrastructure import InfrastructureResource

        self.model = InfrastructureResource
        super().__init__(db)

    async def list_filtered(
        self,
        *,
        resource_type: Optional[str] = None,
        environment: Optional[str] = None,
        is_public: Optional[bool] = None,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[list[Any], int]:
        """List infrastructure resources with optional filters and offset/limit pagination."""
        from app.models.infrastructure import InfrastructureResource, ResourceType

        filters = []
        if resource_type is not None:
            filters.append(
                InfrastructureResource.resource_type == ResourceType(resource_type.lower())
            )

        query = select(InfrastructureResource)
        for clause in filters:
            query = query.where(clause)

        result = await self.db.execute(query.order_by(InfrastructureResource.name))
        items = list(result.scalars().all())

        # Filter JSON fields (environment, is_public) in Python for cross-dialect
        # compatibility between PostgreSQL and SQLite test databases.
        if environment is not None:
            env_lower = environment.lower()
            items = [
                item
                for item in items
                if str(
                    (item.tags or {}).get("env")
                    or (item.tags or {}).get("environment")
                    or (item.configuration or {}).get("environment")
                    or ""
                ).lower()
                == env_lower
            ]

        if is_public is not None:
            items = [item for item in items if self._is_resource_public(item) is is_public]

        total = len(items)
        return items[skip : skip + limit], total

    @staticmethod
    def _is_resource_public(resource: Any) -> bool:
        config = resource.configuration or {}
        for key in ("public", "is_public", "publicly_exposed", "publicly_accessible"):
            if key in config:
                value = config[key]
                if isinstance(value, bool):
                    return value
                if isinstance(value, str):
                    return value.strip().lower() in {"true", "1", "yes"}
        return False

    async def upsert_many(
        self, resources: list[dict[str, Any]]
    ) -> tuple[list[Any], int, int]:
        """
        Idempotently insert or update discovered infrastructure resources.

        Returns:
            Tuple of (persisted_records, created_count, updated_count).
        """
        from app.models.infrastructure import InfrastructureResource, ResourceStatus, ResourceType

        persisted: list[InfrastructureResource] = []
        created_count = 0
        updated_count = 0

        for resource in resources:
            res_type = resource.get("resource_type") or resource.get("type") or "other"
            provider = resource.get("provider") or "simulated"
            status_val = resource.get("status") or "active"

            result = await self.db.execute(
                select(InfrastructureResource).where(
                    InfrastructureResource.name == resource["name"],
                    InfrastructureResource.provider == provider,
                )
            )
            record = result.scalar_one_or_none()
            values = {
                "resource_type": ResourceType(str(res_type).lower()),
                "region": resource.get("region"),
                "configuration": resource.get("configuration") or {},
                "tags": resource.get("tags") or {},
                "status": ResourceStatus(str(status_val).lower()),
            }
            if record is None:
                record = InfrastructureResource(
                    name=resource["name"],
                    provider=provider,
                    **values,
                )
                self.db.add(record)
                created_count += 1
            else:
                for key, value in values.items():
                    setattr(record, key, value)
                updated_count += 1
            persisted.append(record)

        await self.db.flush()
        for record in persisted:
            await self.db.refresh(record)
        return persisted, created_count, updated_count
