"""
Security Analysis Agent   (OBJ-2, FR-02)

Responsibilities:
- Run Checkov against Terraform configurations
- Run Trivy against container images / IaC manifests
- Parse scan results and persist SecurityFinding records
- Assign initial severity and risk scores
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from agents.base_agent import BaseAgent
from modules.scanning.scanner import run_checkov, run_trivy
from sqlalchemy import select


class SecurityScanAgent(BaseAgent):
    """Wraps Checkov and Trivy CLI tools to produce SecurityFinding records."""

    agent_role = "security"
    TERRAFORM_DIR = Path(__file__).resolve().parents[3] / "infrastructure/terraform/simulated"

    def __init__(
        self,
        agent_id: str = "agent-security-001",
        name: str = "security-agent",
        db_session=None,
        governance_agent=None,
    ):
        super().__init__(
            agent_id=agent_id,
            name=name,
            db_session=db_session,
            governance_agent=governance_agent,
        )

    async def _execute(self, operation: str, resource: str, **kwargs) -> list[dict]:
        return await self.scan_all()

    async def scan_all(self) -> list[dict]:
        """Run both IaC scanners concurrently and return a stable unified result."""
        checkov_raw, trivy_raw = await asyncio.gather(
            run_checkov(self.TERRAFORM_DIR), run_trivy(self.TERRAFORM_DIR)
        )
        findings = self._normalise_checkov(checkov_raw) + self._normalise_trivy(trivy_raw)
        await self._persist_findings(findings)
        return findings

    async def run_checkov(self) -> list[dict]:
        """
        Execute: checkov -d <terraform_dir> -o json
        Parse output and return normalised finding dicts.
        """
        raw = await run_checkov(self.TERRAFORM_DIR)
        findings = self._normalise_checkov(raw)
        await self._persist_findings(findings)
        return findings

    async def run_trivy(self) -> list[dict]:
        """
        Execute: trivy config <terraform_dir> --format json
        Parse output and return normalised finding dicts.
        """
        raw = await run_trivy(self.TERRAFORM_DIR)
        findings = self._normalise_trivy(raw)
        await self._persist_findings(findings)
        return findings

    def _normalise_checkov(self, raw: dict | list) -> list[dict]:
        """Map Checkov JSON output to internal finding format."""
        findings = []
        reports = raw if isinstance(raw, list) else [raw]
        for report in reports:
            if not isinstance(report, dict):
                continue
            failed = list(report.get("results", {}).get("failed_checks", []) or [])
            failed.extend(report.get("results_failed_checks", []) or [])
            for item in failed:
                if not isinstance(item, dict):
                    continue
                check_id = str(item.get("check_id") or item.get("id") or "CHECKOV-UNKNOWN")
                title = str(item.get("check_name") or item.get("name") or check_id)
                severity = self._severity(item.get("severity") or item.get("bc_check_id_severity"))
                findings.append(
                    {
                        "scanner": "checkov",
                        "check_id": check_id,
                        "title": title,
                        "description": item.get("description") or item.get("guideline") or title,
                        "severity": severity,
                        "risk_score": self._risk_score(severity),
                        "resource_name": item.get("resource") or item.get("resource_name"),
                        "details": {
                            "file_path": item.get("file_path"),
                            "line_range": item.get("file_line_range") or item.get("lines"),
                            "resource": item.get("resource"),
                            "guideline": item.get("guideline"),
                            "checkov_version": report.get("checkov_version"),
                            "check_type": report.get("check_type"),
                        },
                    }
                )
        return findings

    def _normalise_trivy(self, raw: dict) -> list[dict]:
        """Map Trivy JSON output to internal finding format."""
        findings = []
        for result in raw.get("Results", []) or []:
            target = result.get("Target")
            for item in result.get("Misconfigurations", []) or []:
                severity = self._severity(item.get("Severity"))
                check_id = str(item.get("ID") or "TRIVY-UNKNOWN")
                title = str(item.get("Title") or item.get("Message") or check_id)
                findings.append(
                    {
                        "scanner": "trivy",
                        "check_id": check_id,
                        "title": title,
                        "description": item.get("Message") or item.get("Description") or title,
                        "severity": severity,
                        "risk_score": self._risk_score(severity),
                        "resource_name": item.get("Resource") or target,
                        "details": {
                            "target": target,
                            "resource": item.get("Resource"),
                            "cause_metadata": item.get("CauseMetadata"),
                            "primary_url": item.get("PrimaryURL"),
                            "references": item.get("References", []),
                            "resolution": item.get("Resolution"),
                        },
                    }
                )
        return findings

    @staticmethod
    def _severity(value: Any) -> str:
        severity = str(value or "medium").lower()
        return severity if severity in {"critical", "high", "medium", "low", "info"} else "medium"

    @staticmethod
    def _risk_score(severity: str) -> float:
        return {"critical": 95.0, "high": 80.0, "medium": 55.0, "low": 30.0, "info": 10.0}[severity]

    async def _persist_findings(self, findings: list[dict]) -> None:
        if self.db is None:
            return
        from app.models.finding import FindingStatus, SecurityFinding, Severity
        from app.models.infrastructure import InfrastructureResource

        for finding in findings:
            existing = await self.db.execute(
                select(SecurityFinding).where(
                    SecurityFinding.scanner == finding["scanner"],
                    SecurityFinding.check_id == finding["check_id"],
                    SecurityFinding.title == finding["title"],
                )
            )
            target = str(
                finding["details"].get("target")
                or finding["details"].get("resource")
                or finding["details"].get("file_path")
                or ""
            )
            record = next(
                (
                    row
                    for row in existing.scalars().all()
                    if str(
                        (row.details or {}).get("target")
                        or (row.details or {}).get("resource")
                        or (row.details or {}).get("file_path")
                        or ""
                    )
                    == target
                ),
                None,
            )
            resource_id = None
            resource_name = finding.get("resource_name")
            if resource_name:
                resource_result = await self.db.execute(select(InfrastructureResource))
                resource = next(
                    (
                        item
                        for item in resource_result.scalars().all()
                        if item.name == resource_name
                        or (item.configuration or {}).get("terraform_address") == resource_name
                        or item.name == str(resource_name).split(".")[-1]
                    ),
                    None,
                )
                resource_id = resource.id if resource else None
            values = {
                "resource_id": resource_id,
                "description": finding["description"],
                "severity": Severity(finding["severity"]),
                "status": FindingStatus.OPEN,
                "risk_score": finding["risk_score"],
                "details": finding["details"],
            }
            if record is None:
                self.db.add(
                    SecurityFinding(
                        scanner=finding["scanner"],
                        check_id=finding["check_id"],
                        title=finding["title"],
                        **values,
                    )
                )
            else:
                for key, value in values.items():
                    setattr(record, key, value)
        await self.db.flush()
