"""
Unit tests – Pydantic v2 data contract schemas.
"""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from app.schemas import (
    AgentBase,
    AgentCreate,
    AgentRead,
    AgentRunStateEnum,
    AgentStatusEnum,
    FindingStatusEnum,
    InfrastructureResourceBase,
    InfrastructureResourceCreate,
    InfrastructureResourceRead,
    ResourceStatusEnum,
    ResourceTypeEnum,
    ScannerTypeEnum,
    SecurityFindingBase,
    SecurityFindingCreate,
    SecurityFindingRead,
    SeverityEnum,
)
from pydantic import ValidationError


def test_infrastructure_resource_schemas_valid_and_roundtrip():
    payload = {
        "name": "data-bucket-public",
        "resource_type": "STORAGE",
        "provider": "aws",
        "region": "us-east-1",
        "configuration": {"public": True, "environment": "dev"},
        "tags": {"env": "dev"},
        "status": "ACTIVE",
    }
    base = InfrastructureResourceBase.model_validate(payload)
    assert base.resource_type == ResourceTypeEnum.STORAGE
    assert base.status == ResourceStatusEnum.ACTIVE

    created = InfrastructureResourceCreate(**payload, id="res-1")
    assert created.id == "res-1"

    dumped_json = base.model_dump_json()
    reloaded = InfrastructureResourceBase.model_validate_json(dumped_json)
    assert reloaded == base

    now = datetime.now(timezone.utc)
    orm_obj = SimpleNamespace(
        id="res-1",
        name="data-bucket-public",
        resource_type="storage",
        provider="aws",
        region="us-east-1",
        configuration={"public": True},
        tags={"env": "dev"},
        status="active",
        discovered_at=now,
        updated_at=now,
    )
    read_model = InfrastructureResourceRead.model_validate(orm_obj)
    assert read_model.id == "res-1"
    assert read_model.discovered_at == now


@pytest.mark.parametrize(
    "bad_payload",
    [
        {"name": "", "resource_type": "storage"},
        {"name": "   ", "resource_type": "storage"},
        {"name": "bucket", "resource_type": "invalid_type"},
        {"name": "bucket", "resource_type": "storage", "status": "broken"},
        {"name": 123, "resource_type": "storage"},
        {"name": "bucket", "resource_type": "storage", "tags": "not-a-dict"},
    ],
)
def test_infrastructure_resource_rejects_malformed_inputs(bad_payload):
    with pytest.raises(ValidationError):
        InfrastructureResourceBase.model_validate(bad_payload)


def test_security_finding_schemas_valid_and_roundtrip():
    payload = {
        "resource_id": "res-storage-001",
        "scanner": "CHECKOV",
        "check_id": "CKV_AWS_19",
        "title": "S3 bucket is not encrypted",
        "description": "Missing AES-256 encryption",
        "severity": "HIGH",
        "status": "OPEN",
        "risk_score": 80.0,
        "cve_id": "CVE-2024-12345",
        "cwe_id": "CWE-311",
        "remediation_metadata": {"action": "enable_sse"},
        "details": {"file_path": "/main.tf"},
    }
    finding = SecurityFindingBase.model_validate(payload)
    assert finding.scanner == ScannerTypeEnum.CHECKOV
    assert finding.severity == SeverityEnum.HIGH
    assert finding.status == FindingStatusEnum.OPEN
    assert finding.cve_id == "CVE-2024-12345"
    assert finding.cwe_id == "CWE-311"

    created = SecurityFindingCreate(**payload, id="finding-1")
    assert created.id == "finding-1"

    reloaded = SecurityFindingBase.model_validate_json(finding.model_dump_json())
    assert reloaded == finding

    now = datetime.now(timezone.utc)
    read_model = SecurityFindingRead.model_validate(
        {
            **finding.model_dump(),
            "id": "finding-1",
            "discovered_at": now,
            "updated_at": now,
        }
    )
    assert read_model.id == "finding-1"


@pytest.mark.parametrize(
    "bad_payload",
    [
        {"scanner": "unknown", "check_id": "CKV_1", "title": "t", "severity": "high"},
        {"scanner": "checkov", "check_id": "CKV_1", "title": "t", "severity": "extreme"},
        {"scanner": "checkov", "check_id": "   ", "title": "t", "severity": "high"},
        {"scanner": "checkov", "check_id": "CKV_1", "title": "", "severity": "high"},
        {
            "scanner": "trivy",
            "check_id": "AVD-1",
            "title": "t",
            "severity": "critical",
            "risk_score": 150.0,
        },
        {
            "scanner": "trivy",
            "check_id": "AVD-1",
            "title": "t",
            "severity": "critical",
            "risk_score": -1.0,
        },
        {
            "scanner": "trivy",
            "check_id": "AVD-1",
            "title": "t",
            "severity": "low",
            "cve_id": "INVALID-CVE",
        },
        {
            "scanner": "trivy",
            "check_id": "AVD-1",
            "title": "t",
            "severity": "low",
            "cwe_id": "CWE-abc",
        },
    ],
)
def test_security_finding_rejects_malformed_inputs(bad_payload):
    with pytest.raises(ValidationError):
        SecurityFindingBase.model_validate(bad_payload)


def test_agent_schemas_valid_and_roundtrip():
    payload = {
        "name": "discovery-agent",
        "role": "discovery",
        "permissions": {"allowed_operations": ["discover_infrastructure"]},
        "status": "ACTIVE",
        "is_enabled": True,
        "run_state": "RUNNING",
        "execution_context": {"trace_id": "abc-123"},
    }
    agent = AgentBase.model_validate(payload)
    assert agent.status == AgentStatusEnum.ACTIVE
    assert agent.run_state == AgentRunStateEnum.RUNNING
    assert agent.is_enabled is True

    created = AgentCreate(**payload, id="agent-1")
    assert created.id == "agent-1"

    reloaded = AgentBase.model_validate_json(agent.model_dump_json())
    assert reloaded == agent

    now = datetime.now(timezone.utc)
    read_model = AgentRead.model_validate(
        {
            **agent.model_dump(),
            "id": "agent-1",
            "created_at": now,
            "updated_at": now,
        }
    )
    assert read_model.id == "agent-1"


@pytest.mark.parametrize(
    "bad_payload",
    [
        {"name": "", "role": "discovery"},
        {"name": "discovery", "role": "   "},
        {"name": "discovery", "role": "discovery", "status": "paused"},
        {"name": "discovery", "role": "discovery", "run_state": "crashed"},
        {"name": "discovery", "role": "discovery", "is_enabled": "not-a-bool"},
        {"name": "discovery", "role": "discovery", "execution_context": ["bad"]},
    ],
)
def test_agent_rejects_malformed_inputs(bad_payload):
    with pytest.raises(ValidationError):
        AgentBase.model_validate(bad_payload)

