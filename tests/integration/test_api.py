"""
Integration tests – API health checks and infrastructure endpoints.
"""

import pytest
from app.models.infrastructure import InfrastructureResource
from sqlalchemy import delete


@pytest.mark.asyncio
async def test_docs_accessible(client):
    response = await client.get("/api/docs")
    assert response.status_code in (200, 307)


@pytest.mark.asyncio
async def test_health_endpoint(client):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_discover_and_list_infrastructure_with_filters_and_pagination(client, db_session):
    await db_session.execute(delete(InfrastructureResource))
    await db_session.commit()

    # 1. Trigger discovery from checked-in simulated Terraform HCL
    discover_resp = await client.post("/api/v1/infrastructure/discover")
    assert discover_resp.status_code == 200
    summary = discover_resp.json()
    assert summary["discovered_count"] == 5
    assert summary["created_count"] == 5
    assert summary["updated_count"] == 0
    assert len(summary["resources"]) == 5

    # 2. Re-trigger with uploaded Terraform JSON state payload (updates existing + adds new)
    state_payload = {
        "values": {
            "root_module": {
                "resources": [
                    {
                        "address": "aws_s3_bucket.logs",
                        "type": "aws_s3_bucket",
                        "values": {
                            "bucket": "praxion-audit-logs",
                            "public": False,
                            "tags": {"env": "prod"},
                        },
                    },
                    {
                        "address": "null_resource.public_storage",
                        "type": "null_resource",
                        "values": {
                            "triggers": {
                                "name": "data-bucket-public",
                                "type": "storage",
                                "public": "true",
                                "environment": "staging",
                            }
                        },
                    },
                ]
            }
        }
    }
    upload_resp = await client.post(
        "/api/v1/infrastructure/discover",
        json={"state_json": state_payload, "persist": True},
    )
    assert upload_resp.status_code == 200
    upload_summary = upload_resp.json()
    assert upload_summary["discovered_count"] == 2
    assert upload_summary["created_count"] == 1
    assert upload_summary["updated_count"] == 1

    # 3. Paginated list
    page_resp = await client.get("/api/v1/infrastructure/?limit=2&offset=1")
    assert page_resp.status_code == 200
    page = page_resp.json()
    assert page["total"] == 6
    assert page["limit"] == 2
    assert page["skip"] == 1
    assert page["has_more"] is True
    assert len(page["items"]) == 2
    for item in page["items"]:
        assert {"id", "name", "resource_type", "provider", "discovered_at", "updated_at"} <= set(
            item.keys()
        )

    # 4. Filter by resource_type, environment, and is_public
    storage_resp = await client.get("/api/v1/infrastructure/?resource_type=storage")
    assert storage_resp.status_code == 200
    assert storage_resp.json()["total"] == 2

    prod_resp = await client.get("/api/v1/infrastructure/?environment=prod")
    assert prod_resp.status_code == 200
    assert prod_resp.json()["total"] == 1
    assert prod_resp.json()["items"][0]["name"] == "praxion-audit-logs"

    public_resp = await client.get("/api/v1/infrastructure/?is_public=true")
    assert public_resp.status_code == 200
    assert public_resp.json()["total"] == 1
    public_id = public_resp.json()["items"][0]["id"]

    # 5. Get single resource & 404 on unknown ID
    detail_resp = await client.get(f"/api/v1/infrastructure/{public_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["name"] == "data-bucket-public"

    missing_resp = await client.get("/api/v1/infrastructure/non-existent-id")
    assert missing_resp.status_code == 404


@pytest.mark.asyncio
async def test_discover_non_persistent_error_handling_and_openapi(client, db_session):
    await db_session.execute(delete(InfrastructureResource))
    await db_session.commit()

    dry_run = await client.post(
        "/api/v1/infrastructure/discover",
        json={"persist": False},
    )
    assert dry_run.status_code == 200
    body = dry_run.json()
    assert body["discovered_count"] == 5
    assert body["created_count"] == 0
    assert body["updated_count"] == 0

    list_after_dry = await client.get("/api/v1/infrastructure/")
    assert list_after_dry.status_code == 200
    assert list_after_dry.json()["total"] == 0

    bad_state = await client.post(
        "/api/v1/infrastructure/discover",
        json={"state_json": {"values": "not-an-object"}},
    )
    assert bad_state.status_code == 422

    bad_filter = await client.get("/api/v1/infrastructure/?resource_type=unknown_type")
    assert bad_filter.status_code == 422

    openapi_resp = await client.get("/openapi.json")
    assert openapi_resp.status_code == 200
    paths = openapi_resp.json()["paths"]
    assert "/api/v1/infrastructure/" in paths
    assert "/api/v1/infrastructure/discover" in paths
    assert "/api/v1/infrastructure/{resource_id}" in paths
