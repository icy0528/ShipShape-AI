"""API v1 router aggregation.

Project, scan, approval and remediation routes arrive in later phases.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.endpoints import auth, chat, evaluation, projects, scans, system

api_router = APIRouter()
api_router.include_router(system.router)
api_router.include_router(evaluation.router)
api_router.include_router(auth.router)
api_router.include_router(chat.router)
api_router.include_router(projects.router)
api_router.include_router(scans.router)
