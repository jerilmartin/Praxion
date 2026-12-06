"""
Security Findings endpoints.   (FR-02)
"""

from __future__ import annotations

from typing import Optional

from agents.security.security_agent import SecurityScanAgent
from app.core.deps import DBSession
from app.core.exceptions import NotFoundError
from app.models.finding import FindingStatus, SecurityFinding, Severity
from app.models.infrastructure import InfrastructureResource
from app.schemas.common import PaginatedResponse
from app.schemas.finding import SecurityFindingRead
from fastapi import APIRouter, Query
from modules.scanning.scanner import ScannerExecutionError
from sqlalchemy import select

router = APIRouter()


def _baseline_findings_for_resources(resources: list[InfrastructureResource]) -> list[dict]:
    """
    Deterministic IaC configuration checks when external CLI binaries (Checkov/Trivy)
    are not installed in the local environment.
    """
    findings: list[dict] = []
    for res in resources:
        cfg = res.configuration or {}
        if res.resource_type.value == "storage":
            if str(cfg.get("encryption", "")).lower() in {"", "none", "false"}:
                findings.append(
                    {
                        "scanner": "checkov",
                        "check_id": "CKV_AWS_19",
                        "title": "Ensure S3 bucket has server-side encryption enabled",
                        "description": f"Storage resource '{res.name}' has encryption set to '{cfg.get('encryption', 'none')}'.",
                        "severity": "high",
                        "risk_score": 85.0,
                        "resource_name": res.name,
                        "details": {
                            "resource": cfg.get("terraform_address", res.name),
                            "file_path": "infrastructure/terraform/simulated/main.tf",
                            "remediation": "Enable AES-256 or AWS KMS encryption on the bucket.",
                        },
                    }
                )
            if str(cfg.get("public", "")).lower() in {"true", "1", "yes"}:
                findings.append(
                    {
                        "scanner": "trivy",
                        "check_id": "AVD-AWS-0086",
                        "title": "S3 bucket has public access enabled",
                        "description": f"Storage resource '{res.name}' is publicly exposed.",
                        "severity": "critical",
                        "risk_score": 96.0,
                        "resource_name": res.name,
                        "details": {
                            "target": "infrastructure/terraform/simulated/main.tf",
                            "resource": res.name,
                            "remediation": "Block public ACLs and bucket policies; enforce private access.",
                        },
                    }
                )
        elif res.resource_type.value == "iam":
            if cfg.get("policy") == "AdministratorAccess":
                findings.append(
                    {
                        "scanner": "checkov",
                        "check_id": "CKV_AWS_40",
                        "title": "IAM role uses overly permissive AdministratorAccess policy",
                        "description": f"IAM resource '{res.name}' grants full AdministratorAccess.",
                        "severity": "critical",
                        "risk_score": 95.0,
                        "resource_name": res.name,
                        "details": {
                            "resource": cfg.get("terraform_address", res.name),
                            "file_path": "infrastructure/terraform/simulated/main.tf",
                            "remediation": "Replace AdministratorAccess with least-privilege scoped permissions.",
                        },
                    }
                )
        elif res.resource_type.value == "compute":
            if cfg.get("imdsv2") is False or str(cfg.get("imdsv2", "")).lower() == "false":
                findings.append(
                    {
                        "scanner": "checkov",
                        "check_id": "CKV_AWS_79",
                        "title": "Compute instance does not enforce IMDSv2",
                        "description": f"Compute instance '{res.name}' allows IMDSv1 metadata access.",
                        "severity": "medium",
                        "risk_score": 55.0,
                        "resource_name": res.name,
                        "details": {
                            "resource": cfg.get("terraform_address", res.name),
                            "file_path": "infrastructure/terraform/simulated/main.tf",
                            "remediation": "Set metadata_options.http_tokens = 'required' to enforce IMDSv2.",
                        },
                    }
                )
        elif res.resource_type.value == "network":
            if cfg.get("flow_logs") is False:
                findings.append(
                    {
                        "scanner": "trivy",
                        "check_id": "AVD-AWS-0178",
                        "title": "VPC flow logs are not enabled",
                        "description": f"Network '{res.name}' has VPC flow logging disabled.",
                        "severity": "low",
                        "risk_score": 30.0,
                        "resource_name": res.name,
                        "details": {
                            "target": "infrastructure/terraform/simulated/main.tf",
                            "resource": res.name,
                            "remediation": "Enable VPC flow logs to monitor network traffic.",
                        },
                    }
                )
    return findings


@router.get(
    "/",
    response_model=PaginatedResponse[SecurityFindingRead],
    summary="List security findings",
)
async def list_findings(
    db: DBSession,
    severity: Optional[Severity] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> PaginatedResponse[SecurityFindingRead]:
    query = select(SecurityFinding)
    if severity is not None:
        query = query.where(SecurityFinding.severity == severity)
    rows = list((await db.scalars(query.order_by(SecurityFinding.risk_score.desc()))).all())
    total = len(rows)
    items = [SecurityFindingRead.model_validate(row) for row in rows[offset : offset + limit]]
    return PaginatedResponse.build(items=items, total=total, skip=offset, limit=limit)


@router.post("/scan", summary="Trigger security scan")
async def trigger_scan(db: DBSession) -> dict:
    """Run Checkov/Trivy against simulated infrastructure (with local config fallback) and persist findings."""
    agent = SecurityScanAgent(db_session=db)
    mode = "cli"
    try:
        findings = await agent.scan_all()
    except ScannerExecutionError:
        mode = "simulated-baseline"
        resources = list((await db.scalars(select(InfrastructureResource))).all())
        findings = _baseline_findings_for_resources(resources)
        await agent._persist_findings(findings)

    await db.commit()
    return {
        "scanner_mode": mode,
        "findings_count": len(findings),
        "findings": findings,
    }


@router.get(
    "/{finding_id}",
    response_model=SecurityFindingRead,
    summary="Get finding details",
)
async def get_finding(finding_id: str, db: DBSession) -> SecurityFindingRead:
    record = await db.scalar(select(SecurityFinding).where(SecurityFinding.id == finding_id))
    if record is None:
        raise NotFoundError(f"SecurityFinding '{finding_id}' not found")
    return SecurityFindingRead.model_validate(record)
