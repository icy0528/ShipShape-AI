"""Persistence and scan-time resolution for project architecture rules."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analyzers.base import ArchitectureConfig
from app.core.errors import BadRequestError
from app.models.architecture import ProjectArchitectureRule
from app.models.scan import Scan
from app.schemas.project import (
    ARCHITECTURE_LAYERS,
    ArchitectureRuleData,
    ArchitectureRuleUpdate,
)

DEFAULT_ALLOWED_EDGES: tuple[tuple[str, str], ...] = (
    ("controller", "service"),
    ("service", "repository"),
    ("controller", "domain"),
    ("service", "domain"),
)
DEFAULT_FORBIDDEN_EDGES: tuple[tuple[str, str], ...] = (
    ("controller", "repository"),
    ("repository", "service"),
)


async def get_rule(
    session: AsyncSession, project_id: uuid.UUID
) -> ProjectArchitectureRule | None:
    return await session.scalar(
        select(ProjectArchitectureRule).where(
            ProjectArchitectureRule.project_id == project_id
        )
    )


async def latest_inferred_layers(
    session: AsyncSession, project_id: uuid.UUID
) -> list[str]:
    profile = await session.scalar(
        select(Scan.structure_profile)
        .where(
            Scan.project_id == project_id,
            Scan.structure_profile.is_not(None),
        )
        .order_by(Scan.created_at.desc())
        .limit(1)
    )
    if not isinstance(profile, dict):
        return []
    layers = profile.get("layers")
    if not isinstance(layers, dict):
        return []
    return [layer for layer in ARCHITECTURE_LAYERS if layer in layers]


def build_config(rule: ProjectArchitectureRule | None) -> ArchitectureConfig:
    if rule is None:
        return ArchitectureConfig(
            source="builtin-default",
            version=0,
            confirmed=False,
            forbidden_edges=DEFAULT_FORBIDDEN_EDGES,
            allowed_edges=DEFAULT_ALLOWED_EDGES,
        )
    layers: dict[str, tuple[str, ...]] = {}
    raw_layers = rule.layers if isinstance(rule.layers, dict) else {}
    for layer in ARCHITECTURE_LAYERS:
        values = raw_layers.get(layer)
        if isinstance(values, list):
            layers[layer] = tuple(str(item) for item in values)
    return ArchitectureConfig(
        source="project-confirmed" if rule.status == "confirmed" else "project-draft",
        version=rule.version,
        confirmed=rule.status == "confirmed",
        layers=layers,
        allowed_edges=_edges(rule.allowed_edges),
        forbidden_edges=_edges(rule.forbidden_edges),
    )


def _edges(raw: object) -> tuple[tuple[str, str], ...]:
    if not isinstance(raw, list):
        return ()
    result: list[tuple[str, str]] = []
    for item in raw:
        if isinstance(item, list) and len(item) == 2:
            result.append((str(item[0]), str(item[1])))
    return tuple(result)


def rule_to_data(
    rule: ProjectArchitectureRule | None,
    project_id: uuid.UUID,
    inferred_layers: list[str],
) -> ArchitectureRuleData:
    if rule is None:
        return ArchitectureRuleData(
            project_id=project_id,
            exists=False,
            architecture_type="three_layer",
            allowed_edges=list(DEFAULT_ALLOWED_EDGES),
            forbidden_edges=list(DEFAULT_FORBIDDEN_EDGES),
            status="draft",
            version=0,
            inferred_layers=inferred_layers,
        )
    layers = {
        layer: [str(item) for item in values]
        for layer, values in (rule.layers or {}).items()
        if isinstance(values, list)
    }
    return ArchitectureRuleData(
        project_id=project_id,
        exists=True,
        architecture_type=rule.architecture_type,
        layers=layers,
        allowed_edges=list(_edges(rule.allowed_edges)),
        forbidden_edges=list(_edges(rule.forbidden_edges)),
        status=rule.status,
        version=rule.version,
        confirmed_at=rule.confirmed_at,
        updated_at=rule.updated_at,
        inferred_layers=inferred_layers,
    )


async def save_draft(
    session: AsyncSession,
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: ArchitectureRuleUpdate,
) -> ProjectArchitectureRule:
    rule = await get_rule(session, project_id)
    if rule is None:
        rule = ProjectArchitectureRule(
            project_id=project_id,
            created_by=user_id,
            version=0,
        )
        session.add(rule)
    rule.architecture_type = payload.architecture_type
    rule.layers = {
        layer: list(values) for layer, values in payload.layers.items()
    }
    rule.allowed_edges = [list(edge) for edge in payload.allowed_edges]
    rule.forbidden_edges = [list(edge) for edge in payload.forbidden_edges]
    rule.status = "draft"
    rule.confirmed_at = None
    rule.updated_by = user_id
    await session.commit()
    await session.refresh(rule)
    return rule


async def confirm(
    session: AsyncSession,
    project_id: uuid.UUID,
    user_id: uuid.UUID,
) -> ProjectArchitectureRule:
    rule = await get_rule(session, project_id)
    if rule is None:
        raise BadRequestError(
            "请先保存架构约定，再确认生效。", code="architecture_rules_missing"
        )
    if rule.status != "confirmed":
        rule.status = "confirmed"
        rule.version = (rule.version or 0) + 1
        rule.confirmed_at = datetime.now(UTC)
        rule.updated_by = user_id
        await session.commit()
        await session.refresh(rule)
    return rule
