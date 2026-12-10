"""Evaluation metrics endpoints."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, Request

from app.api.deps import get_current_user
from app.core.responses import success_envelope
from app.evaluation.structure_eval import run_structure_evaluation
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.evaluation import StructureEvaluationData

router = APIRouter(prefix="/evaluation", tags=["evaluation"])


@router.get(
    "/structure",
    response_model=ApiResponse[StructureEvaluationData],
    summary="Structure rule precision/recall on the labeled evaluation set",
)
async def structure_evaluation(
    request: Request,
    user: User = Depends(get_current_user),
) -> dict:
    del user
    report = await asyncio.to_thread(run_structure_evaluation)
    return success_envelope(report.model_dump(mode="json"), request=request)
