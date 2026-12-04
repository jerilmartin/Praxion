import pytest
from agents.discovery.discovery_agent import InfrastructureDiscoveryAgent
from agents.security.security_agent import SecurityScanAgent
from app.models.finding import SecurityFinding
from app.models.infrastructure import InfrastructureResource
from modules.scanning import scanner
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker


def test_discovery_reads_checked_in_simulated_resources():
    agent = InfrastructureDiscoveryAgent()

    resources = agent._resources_from_hcl()

    assert len(resources) == 5
    assert {item["name"]: item["type"] for item in resources} == {
        "web-server-01": "compute",
        "data-bucket-public": "storage",
        "app-admin-role": "iam",
        "app-database-01": "database",
        "main-vpc": "network",
    }
    assert all(item["configuration"]["terraform_address"] for item in resources)


@pytest.mark.asyncio
async def test_discovery_parses_current_and_nested_terraform_show_json():
    agent = InfrastructureDiscoveryAgent()
    state = {
        "values": {
            "root_module": {
                "resources": [
                    {
                        "address": "null_resource.root_item",
                        "type": "null_resource",
                        "values": {"triggers": {"name": "root", "type": "storage"}},
                    }
                ],
                "child_modules": [
                    {
                        "resources": [
                            {
                                "address": "null_resource.child_item",
                                "type": "null_resource",
                                "values": {"triggers": {"name": "child", "type": "compute"}},
                            }
                        ],
                    }
                ],
            },
        },
    }

    resources = await agent._parse_resources(state)

    assert [item["id"] for item in resources] == [
        "null_resource.root_item",
        "null_resource.child_item",
    ]
    assert [item["type"] for item in resources] == ["storage", "compute"]


def test_checkov_and_trivy_results_normalize_to_common_finding_shape():
    agent = SecurityScanAgent()
    checkov = agent._normalise_checkov(
        [
            {
                "check_type": "terraform",
                "results": {
                    "failed_checks": [
                        {
                            "check_id": "CKV_TEST_1",
                            "check_name": "Bucket must be private",
                            "severity": "HIGH",
                            "resource": "null_resource.public_storage",
                            "file_path": "/main.tf",
                            "file_line_range": [10, 12],
                        }
                    ]
                },
            }
        ]
    )
    trivy = agent._normalise_trivy(
        {
            "Results": [
                {
                    "Target": "main.tf",
                    "Misconfigurations": [
                        {
                            "ID": "AVD-TEST-1",
                            "Title": "Encryption required",
                            "Severity": "CRITICAL",
                            "Message": "Storage is unencrypted",
                            "Resource": "public_storage",
                        }
                    ],
                }
            ],
        }
    )

    assert checkov[0]["severity"] == "high"
    assert checkov[0]["risk_score"] == 80.0
    assert checkov[0]["details"]["line_range"] == [10, 12]
    assert trivy[0]["severity"] == "critical"
    assert trivy[0]["resource_name"] == "public_storage"
    assert trivy[0]["details"]["target"] == "main.tf"


@pytest.mark.asyncio
async def test_scanner_accepts_findings_exit_code_and_parses_json(monkeypatch):
    class FakeProcess:
        returncode = 1

        async def communicate(self):
            return b'{"results": []}', b"checks failed"

    async def fake_create_subprocess_exec(*args, **kwargs):
        assert args[0] == "checkov"
        assert "--quiet" in args
        return FakeProcess()

    monkeypatch.setattr(scanner.shutil, "which", lambda _: "/usr/bin/checkov")
    monkeypatch.setattr(scanner.asyncio, "create_subprocess_exec", fake_create_subprocess_exec)

    result = await scanner.run_checkov(scanner.Path("/tmp/terraform"))

    assert result == {"results": []}


@pytest.mark.asyncio
async def test_discovery_resource_upsert_is_idempotent(test_engine):
    session_factory = async_sessionmaker(test_engine, expire_on_commit=False)
    resource = {
        "id": "null_resource.discovery_test",
        "name": "discovery-test-resource",
        "type": "storage",
        "provider": "simulated",
        "region": None,
        "configuration": {"terraform_address": "null_resource.discovery_test"},
        "tags": {},
        "status": "active",
    }
    async with session_factory() as session:
        agent = InfrastructureDiscoveryAgent(db_session=session)
        await agent._persist_resources([resource])
        await session.commit()
        resource["configuration"] = {
            "terraform_address": "null_resource.discovery_test",
            "encrypted": True,
        }
        await agent._persist_resources([resource])
        await session.commit()

        count = await session.scalar(
            select(func.count())
            .select_from(InfrastructureResource)
            .where(
                InfrastructureResource.name == resource["name"],
                InfrastructureResource.provider == resource["provider"],
            )
        )
        saved = await session.scalar(
            select(InfrastructureResource).where(
                InfrastructureResource.name == resource["name"],
                InfrastructureResource.provider == resource["provider"],
            )
        )

    assert count == 1
    assert saved.configuration["encrypted"] is True


@pytest.mark.asyncio
async def test_finding_upsert_is_idempotent(test_engine):
    session_factory = async_sessionmaker(test_engine, expire_on_commit=False)
    finding = {
        "scanner": "trivy",
        "check_id": "AVD-TEST-IDEMPOTENT",
        "title": "Test finding",
        "description": "An unencrypted test resource",
        "severity": "high",
        "risk_score": 80.0,
        "resource_name": None,
        "details": {"target": "test.tf", "resource": "test_resource"},
    }
    async with session_factory() as session:
        agent = SecurityScanAgent(db_session=session)
        await agent._persist_findings([finding])
        await session.commit()
        finding["risk_score"] = 85.0
        await agent._persist_findings([finding])
        await session.commit()

        count = await session.scalar(
            select(func.count())
            .select_from(SecurityFinding)
            .where(
                SecurityFinding.scanner == finding["scanner"],
                SecurityFinding.check_id == finding["check_id"],
            )
        )
        saved = await session.scalar(
            select(SecurityFinding).where(
                SecurityFinding.scanner == finding["scanner"],
                SecurityFinding.check_id == finding["check_id"],
            )
        )

    assert count == 1
    assert saved.risk_score == 85.0
