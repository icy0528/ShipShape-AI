"""Project import orchestration, persistence and read models."""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

from fastapi import UploadFile
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.analyzers.stack_detector import detect_project_profile
from app.core.config import Settings
from app.core.errors import (
    AppError,
    BadRequestError,
    InvalidArchiveError,
    NotFoundError,
    PayloadTooLargeError,
)
from app.models.project import Project, ProjectStatus
from app.models.scan import Scan
from app.schemas.project import (
    ProjectDetail,
    ProjectListData,
    ProjectProfile,
    ProjectSummary,
)
from app.services.project_storage import ProjectStorage
from app.services.scan_service import build_scan_summary, latest_scan_map
from app.services.zip_importer import ArchiveLimits, SafeZipImporter, ZipSecurityError

logger = logging.getLogger(__name__)

UPLOAD_CHUNK_SIZE = 1024 * 1024
CONFIDENCE_RANK = {"high": 0, "medium": 1, "low": 2}


def _clean_name(name: str) -> str:
    cleaned = name.strip()
    if not cleaned:
        raise BadRequestError("项目名称不能为空。", code="invalid_project_name")
    if len(cleaned) > 120:
        raise BadRequestError("项目名称不能超过 120 个字符。", code="invalid_project_name")
    if any(ord(char) < 32 or ord(char) == 127 for char in cleaned):
        raise BadRequestError("项目名称包含控制字符。", code="invalid_project_name")
    return cleaned


def _clean_description(description: str | None) -> str | None:
    if description is None:
        return None
    cleaned = description.strip()
    if not cleaned:
        return None
    if len(cleaned) > 2000:
        raise BadRequestError("项目描述不能超过 2000 个字符。", code="invalid_project_description")
    if any(ord(char) < 32 and char not in "\n\t" for char in cleaned):
        raise BadRequestError("项目描述包含控制字符。", code="invalid_project_description")
    return cleaned


def _load_profile(project: Project) -> ProjectProfile:
    try:
        return ProjectProfile.model_validate(project.profile)
    except ValidationError as exc:
        logger.error("stored project profile is invalid: project_id=%s", project.id)
        raise AppError(
            "存储的项目画像无法解析，请联系管理员。",
            status_code=500,
            code="project_profile_invalid",
        ) from exc


def _top_technologies(profile: ProjectProfile, limit: int = 5) -> list[str]:
    """Primary language first, then framework/database/cache/deployment hints."""

    names: list[str] = []

    def add(name: str) -> bool:
        if name not in names:
            names.append(name)
        return len(names) >= limit

    if profile.primary_language and add(profile.primary_language):
        return names

    for group in (
        profile.languages,
        profile.frameworks,
        profile.databases,
        profile.caches,
        profile.deployment,
    ):
        for item in sorted(
            group,
            key=lambda technology: (
                CONFIDENCE_RANK[technology.confidence],
                technology.name,
            ),
        ):
            if add(item.name):
                return names
    return names


def project_to_summary(
    project: Project,
    latest_scan: Scan | None = None,
    severity_counts: dict[str, int] | None = None,
) -> ProjectSummary:
    profile = _load_profile(project)
    stats = profile.file_stats
    return ProjectSummary(
        id=project.id,
        name=project.name,
        description=project.description,
        status=project.status,
        primary_language=profile.primary_language,
        top_technologies=_top_technologies(profile),
        file_count=stats.total_files,
        total_bytes=stats.total_bytes,
        created_at=project.created_at,
        updated_at=project.updated_at,
        latest_scan=(
            build_scan_summary(latest_scan, project.name, severity_counts)
            if latest_scan is not None
            else None
        ),
    )


def project_to_detail(
    project: Project,
    latest_scan: Scan | None = None,
    severity_counts: dict[str, int] | None = None,
) -> ProjectDetail:
    summary = project_to_summary(project, latest_scan, severity_counts)
    return ProjectDetail(
        **summary.model_dump(),
        source_type=project.source_type,
        profile=_load_profile(project),
    )


class ProjectService:
    def __init__(self, session: AsyncSession, settings: Settings, storage: ProjectStorage) -> None:
        self._session = session
        self._settings = settings
        self._storage = storage

    async def create_from_zip(
        self,
        *,
        owner_id: uuid.UUID,
        name: str,
        description: str | None,
        upload: UploadFile,
    ) -> Project:
        project_name = _clean_name(name)
        project_description = _clean_description(description)
        filename = (upload.filename or "").strip()
        if not filename.lower().endswith(".zip"):
            raise InvalidArchiveError(
                "仅支持 .zip 文件。", details=[{"field": "archive", "rule": "extension"}]
            )

        self._storage.ensure_ready()
        self._storage.cleanup_stale_temp()

        upload_path = self._storage.new_upload_path()
        extract_dir = self._storage.new_extract_dir()
        project_id = uuid.uuid4()
        published_path: Path | None = None

        try:
            await self._save_upload(upload, upload_path)
            importer = SafeZipImporter(ArchiveLimits.from_settings(self._settings))
            archive_stats = await run_in_threadpool(importer.extract, upload_path, extract_dir)
            profile = await run_in_threadpool(detect_project_profile, extract_dir)
            published_path = self._storage.publish(extract_dir, project_id)

            project = Project(
                id=project_id,
                owner_id=owner_id,
                name=project_name,
                description=project_description,
                source_type="zip",
                source_path=self._storage.relative_path(published_path),
                status=ProjectStatus.imported.value,
                profile=profile.model_dump(mode="json"),
                file_stats=profile.file_stats.model_dump(mode="json"),
                error_summary=None,
            )
            self._session.add(project)
            await self._session.commit()
            await self._session.refresh(project)
            logger.info(
                "imported project id=%s files=%d bytes=%d",
                project.id,
                archive_stats.file_count,
                archive_stats.total_bytes,
            )
            return project
        except ZipSecurityError as exc:
            await self._session.rollback()
            raise InvalidArchiveError(
                exc.message, details=[{"field": "archive", "rule": exc.code}]
            ) from exc
        except Exception:
            await self._session.rollback()
            if published_path is not None:
                self._storage.remove(published_path.parent)
            raise
        finally:
            self._storage.remove_upload(upload_path)
            if extract_dir.exists():
                self._storage.remove(extract_dir)

    async def _save_upload(self, upload: UploadFile, destination: Path) -> int:
        total = 0
        try:
            with destination.open("wb") as output:
                while True:
                    chunk = await upload.read(UPLOAD_CHUNK_SIZE)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > self._settings.upload_max_size:
                        limit_mb = self._settings.upload_max_size // (1024 * 1024)
                        raise PayloadTooLargeError(
                            f"ZIP 文件超过 {limit_mb} MB 的上传限制。",
                            details=[{"field": "archive", "rule": "upload_size"}],
                        )
                    output.write(chunk)
        finally:
            await upload.close()

        if total == 0:
            raise InvalidArchiveError(
                "上传的 ZIP 文件为空。", details=[{"field": "archive", "rule": "empty_upload"}]
            )
        return total

    async def list_projects(
        self, owner_id: uuid.UUID, limit: int, offset: int
    ) -> ProjectListData:
        total = await self._session.scalar(
            select(func.count())
            .select_from(Project)
            .where(Project.owner_id == owner_id)
        )
        rows = (
            await self._session.scalars(
                select(Project)
                .where(Project.owner_id == owner_id)
                .order_by(Project.created_at.desc(), Project.id.desc())
                .limit(limit)
                .offset(offset)
            )
        ).all()
        latest = await latest_scan_map(self._session, [project.id for project in rows])
        items = []
        for project in rows:
            scan, counts = latest.get(project.id, (None, None))
            items.append(project_to_summary(project, scan, counts))
        return ProjectListData(
            items=items,
            total=int(total or 0),
            limit=limit,
            offset=offset,
        )

    async def get_project(self, project_id: uuid.UUID) -> Project:
        project = await self._session.get(Project, project_id)
        if project is None:
            raise NotFoundError("项目不存在。", code="project_not_found")
        return project

    async def get_detail(self, project_id: uuid.UUID) -> ProjectDetail:
        project = await self.get_project(project_id)
        latest = await latest_scan_map(self._session, [project_id])
        scan, counts = latest.get(project_id, (None, None))
        return project_to_detail(project, scan, counts)

    async def get_profile(self, project_id: uuid.UUID) -> ProjectProfile:
        return _load_profile(await self.get_project(project_id))
