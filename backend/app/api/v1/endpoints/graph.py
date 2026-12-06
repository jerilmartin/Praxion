"""
Dependency graph endpoints.   (FR-03, OBJ-3)
"""

from __future__ import annotations

from app.core.deps import DBSession
from app.models.infrastructure import InfrastructureResource, ResourceRelationship
from fastapi import APIRouter
from modules.graph.dependency_graph import InfrastructureGraph
from sqlalchemy import select

router = APIRouter()


async def _build_graph(db) -> tuple[InfrastructureGraph, list[dict], list[dict]]:
    resources_orm = list((await db.scalars(select(InfrastructureResource))).all())
    rels_orm = list((await db.scalars(select(ResourceRelationship))).all())

    resources = [
        {
            "id": r.id,
            "name": r.name,
            "resource_type": r.resource_type.value,
            "provider": r.provider,
            "public": str((r.configuration or {}).get("public", "")).lower() in {"true", "1", "yes"},
        }
        for r in resources_orm
    ]

    if rels_orm:
        relationships = [
            {
                "source_id": rel.source_id,
                "target_id": rel.target_id,
                "relation_type": rel.relation_type,
            }
            for rel in rels_orm
        ]
    else:
        # Derive baseline topology edges from discovered resource roles when explicit
        # ResourceRelationship rows have not yet been seeded.
        by_type: dict[str, list[dict]] = {}
        for r in resources:
            by_type.setdefault(r["resource_type"], []).append(r)

        relationships = []
        for net in by_type.get("network", []):
            for comp in by_type.get("compute", []):
                relationships.append(
                    {"source_id": net["id"], "target_id": comp["id"], "relation_type": "hosts"}
                )
        for comp in by_type.get("compute", []):
            for iam in by_type.get("iam", []):
                relationships.append(
                    {"source_id": comp["id"], "target_id": iam["id"], "relation_type": "assumes"}
                )
        for iam in by_type.get("iam", []):
            for target in by_type.get("storage", []) + by_type.get("database", []):
                relationships.append(
                    {"source_id": iam["id"], "target_id": target["id"], "relation_type": "accesses"}
                )

    graph = InfrastructureGraph()
    graph.build_from_db(resources, relationships)
    return graph, resources, relationships


@router.get("/", summary="Return full infrastructure dependency graph")
async def get_graph(db: DBSession) -> dict:
    """Return nodes, edges, and centrality scores for frontend graph visualisation."""
    graph, _, _ = await _build_graph(db)
    data = graph.to_json()
    centrality = graph.centrality_scores()
    return {
        "nodes": data.get("nodes", []),
        "edges": data.get("links", data.get("edges", [])),
        "centrality": centrality,
    }


@router.get("/attack-paths", summary="Analyse potential attack paths")
async def attack_paths(db: DBSession) -> dict:
    """Compute attack paths from compute/network entry points to storage/database assets."""
    graph, resources, _ = await _build_graph(db)
    by_id = {r["id"]: r for r in resources}

    entry_nodes = [r["id"] for r in resources if r["resource_type"] in {"network", "compute"}]
    sensitive_nodes = [r["id"] for r in resources if r["resource_type"] in {"storage", "database"}]

    paths: list[dict] = []
    for src in entry_nodes:
        for dst in sensitive_nodes:
            for path_ids in graph.get_attack_paths(src, dst):
                paths.append(
                    {
                        "source": by_id[src]["name"],
                        "target": by_id[dst]["name"],
                        "nodes": [by_id[nid]["name"] for nid in path_ids],
                        "length": len(path_ids),
                    }
                )
    return {"paths": paths, "count": len(paths)}
