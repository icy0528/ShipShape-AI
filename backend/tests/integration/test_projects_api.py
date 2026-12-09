"""End-to-end project import API tests against real PostgreSQL and disk."""

from __future__ import annotations

import uuid

import httpx
import pytest
from sqlalchemy import text

from app.main import create_app
from app.models.project import Project
from tests.helpers import build_zip, sample_fastapi_project, sample_react_project


@pytest.fixture(autouse=True)
async def clean_projects(app) -> None:
    async with app.state.db.session_factory() as session:
        await session.execute(text("DELETE FROM projects"))
        await session.commit()
    yield


async def upload_project(
    client: httpx.AsyncClient,
    *,
    name: str = "demo-api",
    description: str = "FastAPI demo project",
    payload: bytes | None = None,
    filename: str = "project.zip",
) -> httpx.Response:
    return await client.post(
        "/api/v1/projects",
        data={"name": name, "description": description},
        files={
            "archive": (
                filename,
                payload if payload is not None else build_zip(sample_fastapi_project()),
                "application/zip",
            )
        },
    )


async def project_count(app) -> int:
    async with app.state.db.session_factory() as session:
        result = await session.execute(text("SELECT count(*) FROM projects"))
        return int(result.scalar_one())


async def test_upload_persists_project_and_files(
    client: httpx.AsyncClient, app, test_settings
) -> None:
    response = await upload_project(client)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["success"] is True
    data = body["data"]
    project_id = uuid.UUID(data["id"])
    assert data["status"] == "imported"
    assert data["source_type"] == "zip"
    assert data["profile"]["primary_language"] == "Python"
    assert data["top_technologies"][0] == "Python"
    assert data["profile"]["file_stats"]["total_files"] == 7

    stored = test_settings.project_storage_root / str(project_id) / "original"
    assert (stored / "app" / "main.py").is_file()
    assert (stored / "requirements.txt").read_text().startswith("fastapi")
    assert str(test_settings.project_storage_root) not in response.text
    assert "source_path" not in response.text

    async with app.state.db.session_factory() as session:
        project = await session.get(Project, project_id)
    assert project is not None
    assert project.name == "demo-api"
    assert project.status == "imported"
    assert project.source_path == f"{project_id}/original"
    assert project.profile["frameworks"][0]["key"] in {"fastapi", "nodejs"}


async def test_list_is_paginated(
    client: httpx.AsyncClient, app, test_settings
) -> None:
    first = await upload_project(client, name="first")
    second = await upload_project(
        client,
        name="second",
        payload=build_zip(sample_react_project()),
        filename="ui.zip",
    )
    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text

    uploaded_ids = {first.json()["data"]["id"], second.json()["data"]["id"]}
    page_one = await client.get("/api/v1/projects", params={"limit": 1, "offset": 0})
    page_two = await client.get("/api/v1/projects", params={"limit": 1, "offset": 1})

    assert page_one.status_code == 200
    assert page_two.status_code == 200
    data_one = page_one.json()["data"]
    data_two = page_two.json()["data"]
    assert data_one["total"] == 2
    assert data_two["total"] == 2
    assert len(data_one["items"]) == 1
    assert len(data_two["items"]) == 1
    assert data_one["items"][0]["id"] != data_two["items"][0]["id"]
    assert {data_one["items"][0]["id"], data_two["items"][0]["id"]} == uploaded_ids
    assert data_one["limit"] == 1


async def test_detail_and_profile_endpoints(client: httpx.AsyncClient) -> None:
    created = await upload_project(client)
    project_id = created.json()["data"]["id"]

    detail = await client.get(f"/api/v1/projects/{project_id}")
    profile = await client.get(f"/api/v1/projects/{project_id}/profile")

    assert detail.status_code == 200
    assert profile.status_code == 200
    detail_data = detail.json()["data"]
    profile_data = profile.json()["data"]
    assert detail_data["id"] == project_id
    assert detail_data["name"] == "demo-api"
    assert detail_data["profile"]["databases"][0]["key"] == "postgresql"
    assert profile_data["primary_language"] == "Python"
    assert "source_path" not in detail.text


async def test_unknown_and_malformed_ids_return_404(client: httpx.AsyncClient) -> None:
    unknown = await client.get(f"/api/v1/projects/{uuid.uuid4()}")
    malformed = await client.get("/api/v1/projects/not-a-uuid")

    for response in (unknown, malformed):
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "project_not_found"


async def test_invalid_zip_is_rejected_without_side_effects(
    client: httpx.AsyncClient, app, test_settings
) -> None:
    response = await upload_project(client, payload=b"definitely not a zip")

    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == "invalid_archive"
    assert body["error"]["details"][0]["rule"] == "corrupt_archive"
    assert (await project_count(app)) == 0
    assert str(test_settings.project_storage_root) not in response.text
    project_dirs = [
        entry
        for entry in test_settings.project_storage_root.iterdir()
        if entry.is_dir() and entry.name != ".tmp"
    ]
    assert project_dirs == []


async def test_path_traversal_is_rejected(client: httpx.AsyncClient) -> None:
    response = await upload_project(
        client, payload=build_zip({"../escape.txt": b"evil"})
    )

    assert response.status_code == 400
    assert response.json()["error"]["details"][0]["rule"] == "path_traversal"


async def test_empty_archive_is_rejected(client: httpx.AsyncClient) -> None:
    response = await upload_project(client, payload=build_zip({}))

    assert response.status_code == 400
    assert response.json()["error"]["details"][0]["rule"] == "empty_archive"


async def test_upload_limit_returns_413(test_settings) -> None:
    settings = test_settings.model_copy(
        update={
            "upload_max_size": 128,
            "project_storage_root": test_settings.project_storage_root.parent / "small",
        }
    )
    app = create_app(settings)
    try:
        from tests.auth_helpers import auth_client, create_user_token

        _, token = await create_user_token(app)
        async with auth_client(app, token) as client:
            response = await client.post(
                "/api/v1/projects",
                data={"name": "too-large"},
                files={"archive": ("big.zip", b"x" * 1024, "application/zip")},
            )
            listing = await client.get("/api/v1/projects")
    finally:
        await app.state.db.dispose()

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"
    assert listing.json()["data"]["total"] == 0
    if settings.project_storage_root.exists():
        leftovers = [
            entry
            for entry in settings.project_storage_root.iterdir()
            if entry.name != ".tmp"
        ]
        assert leftovers == []


async def test_blank_name_is_rejected(client: httpx.AsyncClient) -> None:
    response = await upload_project(client, name="   ")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_project_name"


async def test_non_zip_filename_is_rejected(client: httpx.AsyncClient) -> None:
    response = await upload_project(client, filename="project.tar.gz")

    assert response.status_code == 400
    assert response.json()["error"]["details"][0]["rule"] == "extension"


async def test_missing_archive_field_returns_422(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/v1/projects", data={"name": "no-file"})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
