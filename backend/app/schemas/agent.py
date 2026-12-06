"""
Pydantic v2 schemas for AI agents, run states, and execution context.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AgentStatusEnum(str, Enum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DECOMMISSIONED = "decommissioned"


class AgentRunStateEnum(str, Enum):
    IDLE = "idle"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    BLOCKED = "blocked"


class AgentBase(BaseModel):
    """Core data contract for AI agent identity, run state, and execution context."""

    name: str = Field(..., min_length=1, max_length=128)
    role: str = Field(..., min_length=1, max_length=64)
    permissions: dict[str, Any] = Field(default_factory=dict)
    status: AgentStatusEnum = AgentStatusEnum.ACTIVE
    is_enabled: bool = True
    run_state: AgentRunStateEnum = AgentRunStateEnum.IDLE
    execution_context: dict[str, Any] = Field(default_factory=dict)

    @field_validator("name", "role")
    @classmethod
    def validate_non_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("must not be empty or whitespace")
        return stripped

    @field_validator("status", "run_state", mode="before")
    @classmethod
    def normalize_enum_case(cls, value: Any) -> Any:
        return value.lower() if isinstance(value, str) else value


class AgentCreate(AgentBase):
    """Schema for registering an agent."""

    id: Optional[str] = Field(default=None, min_length=1)


class AgentRead(AgentBase):
    """Schema returned by agent endpoints."""

    id: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

