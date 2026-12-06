"""
Infrastructure Discovery Agent   (OBJ-1, FR-01)

Responsibilities:
- Load simulated Terraform state / resource definitions
- Enumerate compute, storage, network, IAM and container resources
- Persist discovered resources to the database
- Build initial resource inventory
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from agents.base_agent import BaseAgent
from app.db.repository import InfrastructureResourceRepository


class InfrastructureDiscoveryAgent(BaseAgent):
    """Discovers and inventories simulated cloud resources."""

    agent_role = "discovery"
    TERRAFORM_DIR = Path(__file__).resolve().parents[3] / "infrastructure/terraform/simulated"

    def __init__(
        self,
        agent_id: str = "agent-discovery-001",
        name: str = "discovery-agent",
        db_session=None,
        governance_agent=None,
    ):
        super().__init__(
            agent_id=agent_id,
            name=name,
            db_session=db_session,
            governance_agent=governance_agent,
        )
        self.last_persist_summary: dict[str, Any] = {
            "created_count": 0,
            "updated_count": 0,
            "records": [],
        }

    async def run(
        self,
        operation: str | dict[str, Any] = "discover_infrastructure",
        resource: str = "*",
        **kwargs,
    ) -> Any:
        """Support both `run(state_json)` and `run(operation, resource=..., state_json=...)`."""
        if isinstance(operation, dict) and "state_json" not in kwargs:
            kwargs["state_json"] = operation
            operation = "discover_infrastructure"
        return await super().run(operation=operation, resource=resource, **kwargs)

    async def _execute(self, operation: str, resource: str, **kwargs) -> Any:
        return await self.discover(
            state_json=kwargs.get("state_json"),
            persist=kwargs.get("persist", True),
        )

    async def discover(
        self,
        state_json: dict[str, Any] | None = None,
        persist: bool = True,
    ) -> list[dict[str, Any]]:
        """
        Scan simulated infrastructure definitions (or supplied Terraform JSON) and return resource list.

        Returns:
            List of resource dicts with keys: id, name, type, provider, region, configuration, tags, status.
        """
        state = state_json if state_json is not None else await self._load_terraform_state()
        resources = await self._parse_resources(state)
        self.last_persist_summary = {"created_count": 0, "updated_count": 0, "records": []}
        if persist and self.db is not None:
            await self._persist_resources(resources)
        return resources

    async def _load_terraform_state(self) -> dict:
        """Load local Terraform state, or derive inventory from checked-in HCL."""
        state_path = self.TERRAFORM_DIR / "terraform.tfstate"
        if state_path.is_file():
            try:
                return json.loads(state_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise ValueError(f"Unable to read Terraform state at {state_path}: {exc}") from exc
        if not self.TERRAFORM_DIR.is_dir():
            raise FileNotFoundError(f"Terraform directory not found: {self.TERRAFORM_DIR}")
        # State is generated locally and is not committed. The checked-in simulated
        # configuration is therefore the deterministic first-run inventory source.
        return {"_configuration_resources": self._resources_from_hcl()}

    async def _parse_resources(self, state: dict) -> list[dict[str, Any]]:
        """Normalize Terraform v4 state, show -json output, or local HCL resources."""
        if not isinstance(state, dict):
            raise ValueError("Terraform state payload must be a JSON object")
        if "_configuration_resources" in state:
            return state["_configuration_resources"]

        raw_resources: list[dict[str, Any]] = []
        values_section = state.get("values")
        if values_section is not None and not isinstance(values_section, dict):
            raise ValueError("Terraform state 'values' must be an object")
        values = (values_section or {}).get("root_module")
        if values is not None and not isinstance(values, dict):
            raise ValueError("Terraform state 'values.root_module' must be an object")

        def visit_module(module: dict[str, Any]) -> None:
            resources_list = module.get("resources", [])
            children = module.get("child_modules", [])
            if not isinstance(resources_list, list) or not isinstance(children, list):
                raise ValueError("Terraform module 'resources' and 'child_modules' must be lists")
            raw_resources.extend(resources_list)
            for child in children:
                if not isinstance(child, dict):
                    raise ValueError("Terraform child module entries must be objects")
                visit_module(child)

        if values:
            visit_module(values)
        else:
            modules = state.get("modules", [])
            if not isinstance(modules, list):
                raise ValueError("Terraform state 'modules' must be a list")
            for module in modules:  # terraform.tfstate v4
                if not isinstance(module, dict):
                    raise ValueError("Terraform module entries must be objects")
                raw_resources.extend(
                    resource
                    for resource in module.get("resources", [])
                    if resource.get("mode", "managed") == "managed"
                )

        result = []
        for item in raw_resources:
            instances = item.get("instances") or [item]
            for instance in instances:
                attrs = instance.get("attributes") or instance.get("values") or {}
                address = item.get("address") or (
                    f"{item.get('type', 'resource')}.{item.get('name', 'unknown')}"
                )
                result.append(self._resource_record(address, item.get("type", ""), attrs))
        return result

    def _resources_from_hcl(self) -> list[dict[str, Any]]:
        """Read the simple literal simulated resource blocks without Terraform installed."""
        records = []
        pattern = re.compile(r'resource\s+"([^"]+)"\s+"([^"]+)"\s*\{')
        for path in sorted(self.TERRAFORM_DIR.glob("*.tf")):
            source = path.read_text(encoding="utf-8")
            for match in pattern.finditer(source):
                depth, end = 1, match.end()
                while end < len(source) and depth:
                    if source[end] == "{":
                        depth += 1
                    elif source[end] == "}":
                        depth -= 1
                    end += 1
                body = source[match.end() : end - 1]
                triggers_match = re.search(r"triggers\s*=\s*\{([^}]*)\}", body, re.S)
                attrs = {}
                if triggers_match:
                    for key, value in re.findall(
                        r'([\w-]+)\s*=\s*"([^"]*)"', triggers_match.group(1)
                    ):
                        attrs[key] = value
                records.append(
                    self._resource_record(
                        f"{match.group(1)}.{match.group(2)}", match.group(1), attrs
                    )
                )
        return records

    @staticmethod
    def _resource_record(address: str, terraform_type: str, attrs: dict) -> dict[str, Any]:
        config = dict(attrs)
        triggers = attrs.get("triggers")
        if isinstance(triggers, dict):
            config = {**attrs, **triggers}
        config["terraform_address"] = address
        identifier = config.get("arn") or config.get("id") or address
        config["identifier"] = identifier
        if "arn" in config and config["arn"]:
            config["arn"] = str(config["arn"])

        raw_tags = config.get("tags_all") or config.get("tags")
        tags = (
            {str(k): str(v) for k, v in raw_tags.items()}
            if isinstance(raw_tags, dict)
            else {}
        )

        resource_type = str(config.get("type") or "other").lower()
        if resource_type not in {"compute", "storage", "database", "network", "iam", "container"}:
            if "instance" in terraform_type:
                resource_type = "compute"
            elif "bucket" in terraform_type:
                resource_type = "storage"
            elif "iam" in terraform_type or "role" in terraform_type:
                resource_type = "iam"
            elif any(
                part in terraform_type for part in ("vpc", "subnet", "network", "security_group")
            ):
                resource_type = "network"
            elif "db" in terraform_type:
                resource_type = "database"
        return {
            "id": str(identifier),
            "name": str(config.get("name") or config.get("bucket") or address.rsplit(".", 1)[-1]),
            "type": resource_type,
            "provider": (
                "simulated"
                if terraform_type.startswith("null_")
                else terraform_type.split("_", 1)[0]
            ),
            "region": config.get("region"),
            "configuration": config,
            "tags": tags,
            "status": "active",
        }

    async def _persist_resources(self, resources: list[dict[str, Any]]) -> None:
        repo = InfrastructureResourceRepository(self.db)
        records, created_count, updated_count = await repo.upsert_many(resources)
        self.last_persist_summary = {
            "created_count": created_count,
            "updated_count": updated_count,
            "records": records,
        }
