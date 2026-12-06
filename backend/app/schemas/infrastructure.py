"""
Pydantic v2 schemas for infrastructure resources and discovery runs.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ResourceTypeEnum(str, Enum):
    COMPUTE = "compute"
    STORAGE = "storage"
    DATABASE = "database"
    NETWORK = "network"
    IAM = "iam"
    CONTAINER = "container"
    OTHER = "other"


class ResourceStatusEnum(str, Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    UNKNOWN = "unknown"


class InfrastructureResourceBase(BaseModel):
    """Core data contract for a discovered or simulated cloud resource."""

    name: str = Field(..., min_length=1, max_length=255)
    resource_type: ResourceTypeEnum
    provider: str = Field(default="simulated", min_length=1, max_length=64)
    region: Optional[str] = Field(default=None, max_length=64)
    configuration: dict[str, Any] = Field(default_factory=dict)
    tags: dict[str, str] = Field(default_factory=dict)
    status: ResourceStatusEnum = ResourceStatusEnum.ACTIVE

    @field_validator("name", "provider")
    @classmethod
    def validate_non_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("must not be empty or whitespace")
        return stripped

    @field_validator("resource_type", mode="before")
    @classmethod
    def normalize_resource_type(cls, value: Any) -> Any:
        return value.lower() if isinstance(value, str) else value

    @field_validator("status", mode="before")
    @classmethod
    def normalize_status(cls, value: Any) -> Any:
        return value.lower() if isinstance(value, str) else value


class InfrastructureResourceCreate(InfrastructureResourceBase):
    """Schema used when creating or upserting an infrastructure resource."""

    id: Optional[str] = Field(default=None, min_length=1)


class InfrastructureResourceRead(InfrastructureResourceBase):
    """Schema returned by infrastructure API endpoints."""

    id: str
    discovered_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DiscoveryTriggerRequest(BaseModel):
    """Optional payload for POST /api/v1/infrastructure/discover."""

    state_json: Optional[dict[str, Any]] = Field(
        default=None,
        description="Optional raw Terraform JSON state payload. When omitted, reads local simulated Terraform state or HCL.",
    )
    persist: bool = Field(
        default=True,
        description="Persist discovered resources into the database inventory.",
    )


class DiscoveryRunSummary(BaseModel):
    """Summary returned after a discovery run."""

    discovered_count: int = Field(..., ge=0)
    created_count: int = Field(..., ge=0)
    updated_count: int = Field(..., ge=0)
    resources: list[InfrastructureResourceRead] = Field(default_factory=list)
