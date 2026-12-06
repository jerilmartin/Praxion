"""
Pydantic v2 schemas for security scan findings.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SeverityEnum(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class FindingStatusEnum(str, Enum):
    OPEN = "open"
    REMEDIATED = "remediated"
    ACCEPTED = "accepted"
    FALSE_POSITIVE = "false_positive"


class ScannerTypeEnum(str, Enum):
    CHECKOV = "checkov"
    TRIVY = "trivy"
    CUSTOM = "custom"


class SecurityFindingBase(BaseModel):
    """Core data contract for normalized security findings."""

    resource_id: Optional[str] = Field(default=None, min_length=1)
    scanner: ScannerTypeEnum
    check_id: str = Field(..., min_length=1, max_length=128)
    title: str = Field(..., min_length=1, max_length=512)
    description: Optional[str] = None
    severity: SeverityEnum
    status: FindingStatusEnum = FindingStatusEnum.OPEN
    risk_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    cve_id: Optional[str] = Field(default=None, pattern=r"^CVE-\d{4}-\d{4,}$")
    cwe_id: Optional[str] = Field(default=None, pattern=r"^CWE-\d+$")
    remediation_metadata: dict[str, Any] = Field(default_factory=dict)
    details: dict[str, Any] = Field(default_factory=dict)

    @field_validator("check_id", "title")
    @classmethod
    def validate_non_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("must not be empty or whitespace")
        return stripped

    @field_validator("severity", "status", "scanner", mode="before")
    @classmethod
    def normalize_enum_case(cls, value: Any) -> Any:
        return value.lower() if isinstance(value, str) else value


class SecurityFindingCreate(SecurityFindingBase):
    """Schema used to create a security finding."""

    id: Optional[str] = Field(default=None, min_length=1)


class SecurityFindingRead(SecurityFindingBase):
    """Schema returned by security finding API endpoints."""

    id: str
    discovered_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

