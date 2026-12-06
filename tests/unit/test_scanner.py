"""
Unit & offline integration tests for the security scanning subsystem:
  - backend/modules/scanning/scanner.py
  - backend/agents/security/security_agent.py
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from agents.security.security_agent import SecurityScanAgent
from app.models.finding import SecurityFinding
from app.models.infrastructure import InfrastructureResource, ResourceStatus, ResourceType
from modules.scanning import scanner
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker


# ── Normalizer tests (empty, single, multi-finding, malformed items) ──────────


def test_normalise_checkov_empty_and_malformed_shapes():
    agent = SecurityScanAgent()

    assert agent._normalise_checkov({}) == []
    assert agent._normalise_checkov([]) == []
    assert agent._normalise_checkov(["not-a-dict"]) == []
    assert agent._normalise_checkov({"results": {"failed_checks": []}}) == []
    assert agent._normalise_checkov({"results": {"failed_checks": ["bad-item"]}}) == []


def test_normalise_checkov_single_multi_and_unknown_severity():
    agent = SecurityScanAgent()
    payload = [
        {
            "check_type": "terraform",
            "checkov_version": "3.2.288",
            "results": {
                "failed_checks": [
                    {
                        "check_id": "CKV_AWS_19",
                        "check_name": "Ensure S3 bucket has encryption enabled",
                        "severity": "HIGH",
                        "resource": "null_resource.public_storage",
                        "file_path": "/main.tf",
                        "file_line_range": [45, 53],
                    },
                    {
                        "id": "CKV_AWS_20",
                        "name": "Ensure S3 bucket is private",
                        "bc_check_id_severity": "CRITICAL",
                        "resource": "null_resource.public_storage",
                        "file_path": "/main.tf",
                        "lines": [45, 53],
                    },
                ]
            },
            "results_failed_checks": [
                {
                    "check_id": "CKV_CUSTOM_1",
                    "check_name": "Custom check",
                    "severity": "UNRECOGNIZED",
                    "resource": "null_resource.web_server",
                }
            ],
        }
    ]

    findings = agent._normalise_checkov(payload)
    assert len(findings) == 3
    assert [f["severity"] for f in findings] == ["high", "critical", "medium"]
    assert [f["risk_score"] for f in findings] == [80.0, 95.0, 55.0]
    assert findings[0]["details"]["checkov_version"] == "3.2.288"
    assert findings[1]["details"]["line_range"] == [45, 53]


def test_normalise_trivy_empty_single_and_multi_findings():
    agent = SecurityScanAgent()

    assert agent._normalise_trivy({}) == []
    assert agent._normalise_trivy({"Results": []}) == []
    assert agent._normalise_trivy({"Results": [{"Target": "main.tf", "Misconfigurations": None}]}) == []

    payload = {
        "Results": [
            {
                "Target": "main.tf",
                "Misconfigurations": [
                    {
                        "ID": "AVD-AWS-0086",
                        "Title": "Public access block missing",
                        "Severity": "CRITICAL",
                        "Message": "Bucket allows public access",
                        "Resource": "data-bucket-public",
                    },
                    {
                        "ID": "AVD-AWS-0087",
                        "Title": "Versioning disabled",
                        "Severity": "LOW",
                        "Description": "Enable versioning",
                        "Resource": "data-bucket-public",
                    },
                ],
            }
        ]
    }

    findings = agent._normalise_trivy(payload)
    assert len(findings) == 2
    assert findings[0]["severity"] == "critical"
    assert findings[0]["risk_score"] == 95.0
    assert findings[1]["severity"] == "low"
    assert findings[1]["risk_score"] == 30.0
    assert findings[1]["description"] == "Enable versioning"


# ── Scanner CLI runner resilience tests (offline via monkeypatch) ─────────────


@pytest.mark.asyncio
async def test_scanner_missing_binary_and_os_error(monkeypatch):
    monkeypatch.setattr(scanner.shutil, "which", lambda _: None)
    with pytest.raises(scanner.ScannerExecutionError, match="not installed"):
        await scanner.run_checkov(Path("/tmp/terraform"))
    with pytest.raises(scanner.ScannerExecutionError, match="not installed"):
        await scanner.run_trivy(Path("/tmp/terraform"))

    monkeypatch.setattr(scanner.shutil, "which", lambda _: "/usr/bin/tool")

    async def raise_os_error(*args, **kwargs):
        raise OSError("permission denied")

    monkeypatch.setattr(scanner.asyncio, "create_subprocess_exec", raise_os_error)
    with pytest.raises(scanner.ScannerExecutionError, match="Unable to start"):
        await scanner.run_trivy(Path("/tmp/terraform"))


@pytest.mark.asyncio
async def test_scanner_empty_stdout_and_valid_exit_codes(monkeypatch):
    monkeypatch.setattr(scanner.shutil, "which", lambda _: "/usr/bin/tool")

    class EmptyZeroProc:
        returncode = 0

        async def communicate(self):
            return b"   \n", b""

    async def fake_empty_zero(*args, **kwargs):
        return EmptyZeroProc()

    monkeypatch.setattr(scanner.asyncio, "create_subprocess_exec", fake_empty_zero)
    assert await scanner.run_checkov(Path("/tmp/terraform")) == {}

    class ValidTrivyProc:
        returncode = 0

        async def communicate(self):
            return b'{"Results": []}', b""

    async def fake_valid_trivy(*args, **kwargs):
        assert args[:2] == ("trivy", "config")
        return ValidTrivyProc()

    monkeypatch.setattr(scanner.asyncio, "create_subprocess_exec", fake_valid_trivy)
    assert await scanner.run_trivy(Path("/tmp/terraform")) == {"Results": []}


@pytest.mark.asyncio
async def test_scanner_malformed_json_and_unexpected_root_type(monkeypatch):
    monkeypatch.setattr(scanner.shutil, "which", lambda _: "/usr/bin/tool")

    class MalformedProc:
        returncode = 0

        async def communicate(self):
            return b"{not-valid-json", b"parse error"

    async def fake_malformed(*args, **kwargs):
        return MalformedProc()

    monkeypatch.setattr(scanner.asyncio, "create_subprocess_exec", fake_malformed)
    with pytest.raises(scanner.ScannerExecutionError, match="invalid JSON"):
        await scanner.run_checkov(Path("/tmp/terraform"))

    class ScalarJsonProc:
        returncode = 0

        async def communicate(self):
            return b"42", b""

    async def fake_scalar(*args, **kwargs):
        return ScalarJsonProc()

    monkeypatch.setattr(scanner.asyncio, "create_subprocess_exec", fake_scalar)
    with pytest.raises(scanner.ScannerExecutionError, match="unexpected JSON"):
        await scanner.run_trivy(Path("/tmp/terraform"))


@pytest.mark.asyncio
async def test_scanner_nonzero_exit_codes_and_timeout(monkeypatch):
    monkeypatch.setattr(scanner.shutil, "which", lambda _: "/usr/bin/tool")

    class ErrorEmptyProc:
        returncode = 2

        async def communicate(self):
            return b"", b"fatal cli failure"

    async def fake_error_empty(*args, **kwargs):
        return ErrorEmptyProc()

    monkeypatch.setattr(scanner.asyncio, "create_subprocess_exec", fake_error_empty)
    with pytest.raises(scanner.ScannerExecutionError, match="exited 2"):
        await scanner.run_trivy(Path("/tmp/terraform"))

    class ErrorJsonProc:
        returncode = 2

        async def communicate(self):
            return b'{"error": true}', b"invalid flag"

    async def fake_error_json(*args, **kwargs):
        return ErrorJsonProc()

    monkeypatch.setattr(scanner.asyncio, "create_subprocess_exec", fake_error_json)
    with pytest.raises(scanner.ScannerExecutionError, match="exited 2"):
        await scanner.run_checkov(Path("/tmp/terraform"))

    class HangingProc:
        def __init__(self):
            self.killed = False
            self.waited = False

        async def communicate(self):
            raise TimeoutError("timed out")

        def kill(self):
            self.killed = True

        async def wait(self):
            self.waited = True

    hanging = HangingProc()

    async def fake_hanging(*args, **kwargs):
        return hanging

    monkeypatch.setattr(scanner.asyncio, "create_subprocess_exec", fake_hanging)
    with pytest.raises(scanner.ScannerExecutionError, match="timeout"):
        await scanner._run_json(["trivy", "config", "."], "Trivy", timeout=1)
    assert hanging.killed is True
    assert hanging.waited is True


# ── SecurityScanAgent end-to-end offline execution + DB linking ───────────────


@pytest.mark.asyncio
async def test_security_scan_agent_scan_all_links_resources_offline(test_engine, monkeypatch):
    class AllowGov:
        async def authorize(self, agent_id, operation, resource):
            return operation == "scan_infrastructure"

    async def fake_run_checkov(_target_dir):
        return {
            "check_type": "terraform",
            "results": {
                "failed_checks": [
                    {
                        "check_id": "CKV_AWS_19",
                        "check_name": "Bucket unencrypted",
                        "severity": "HIGH",
                        "resource": "null_resource.public_storage",
                        "file_path": "/main.tf",
                    }
                ]
            },
        }

    async def fake_run_trivy(_target_dir):
        return {
            "Results": [
                {
                    "Target": "main.tf",
                    "Misconfigurations": [
                        {
                            "ID": "AVD-AWS-0001",
                            "Title": "Public bucket",
                            "Severity": "CRITICAL",
                            "Resource": "data-bucket-public",
                        }
                    ],
                }
            ]
        }

    monkeypatch.setattr("agents.security.security_agent.run_checkov", fake_run_checkov)
    monkeypatch.setattr("agents.security.security_agent.run_trivy", fake_run_trivy)

    session_factory = async_sessionmaker(test_engine, expire_on_commit=False)
    async with session_factory() as session:
        resource = InfrastructureResource(
            name="data-bucket-public",
            resource_type=ResourceType.STORAGE,
            provider="simulated",
            configuration={"terraform_address": "null_resource.public_storage"},
            tags={},
            status=ResourceStatus.ACTIVE,
        )
        session.add(resource)
        await session.flush()

        agent = SecurityScanAgent(db_session=session, governance_agent=AllowGov())
        findings = await agent.run("scan_infrastructure")
        await session.commit()

        assert len(findings) == 2
        saved = list((await session.scalars(select(SecurityFinding))).all())
        assert len(saved) == 2
        assert all(row.resource_id == resource.id for row in saved)

        # Verify single-scanner entry points work offline too
        assert len(await agent.run_checkov()) == 1
        assert len(await agent.run_trivy()) == 1
