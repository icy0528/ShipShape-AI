"""Persistent database-backed scan worker (single-process, single replica)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import uuid

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.analyzers.registry import AnalyzerRegistry
from app.core.config import Settings
from app.graph.workflow import WorkflowService
from app.models.scan import Scan, ScanStatus
from app.services.project_storage import ProjectStorage
from app.services.scan_events import ScanEventService
from app.services.scan_runner import ScanRunner

logger = logging.getLogger(__name__)


class ScanWorker:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
        storage: ProjectStorage,
        registry: AnalyzerRegistry,
        workflow: WorkflowService | None = None,
        events: ScanEventService | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._runner = ScanRunner(
            session_factory,
            settings,
            storage,
            registry,
            workflow=workflow,
            events=events,
        )
        self._wake = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._enabled = settings.scan_worker_enabled

    async def start(self) -> None:
        if not self._enabled or self._task is not None:
            return
        try:
            await self.recover()
        except Exception:  # noqa: BLE001 - keep the API process alive
            logger.exception("scan worker recovery failed")
        self._task = asyncio.create_task(self._loop(), name="shipshape-scan-worker")
        logger.info("scan worker started (poll=%ss)", self._settings.scan_worker_poll_seconds)

    async def stop(self) -> None:
        if self._task is None:
            return
        self._task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self._task
        self._task = None
        logger.info("scan worker stopped")

    def wake(self) -> None:
        self._wake.set()

    async def recover(self) -> None:
        """Requeue scans interrupted by a process restart."""

        async with self._session_factory() as session:
            result = await session.execute(
                update(Scan)
                .where(Scan.status == ScanStatus.running.value)
                .values(
                    status=ScanStatus.queued.value,
                    current_stage="queued",
                    progress=0,
                    started_at=None,
                    finished_at=None,
                    error_summary=None,
                    updated_at=func.now(),
                )
            )
            await session.commit()
        if result.rowcount:
            logger.warning("requeued %s interrupted scan(s)", result.rowcount)

    async def _loop(self) -> None:
        while True:
            try:
                scan_id = await self._next_scan()
                if scan_id is None:
                    self._wake.clear()
                    with contextlib.suppress(asyncio.TimeoutError):
                        await asyncio.wait_for(
                            self._wake.wait(),
                            timeout=self._settings.scan_worker_poll_seconds,
                        )
                    continue
                await self._runner.run(scan_id)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - worker must survive one bad scan
                logger.exception("scan worker iteration failed")
                await asyncio.sleep(min(5.0, self._settings.scan_worker_poll_seconds))

    async def _next_scan(self) -> uuid.UUID | None:
        async with self._session_factory() as session:
            return await session.scalar(
                select(Scan.id)
                .where(Scan.status == ScanStatus.queued.value)
                .order_by(Scan.created_at.asc(), Scan.id.asc())
                .limit(1)
            )
