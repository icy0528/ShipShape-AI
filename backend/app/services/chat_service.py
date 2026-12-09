"""Project-scoped assistant with persisted, permission-checked context."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ServiceUnavailableError
from app.llm.base import LLMProvider, LLMProviderError
from app.models.chat import ChatMessage, ChatThread
from app.models.project import Project
from app.models.scan import Finding, Scan
from app.schemas.chat import ChatMessageData, ChatThreadData

MAX_HISTORY_MESSAGES = 10
MAX_FINDINGS_IN_CONTEXT = 25


def message_to_data(message: ChatMessage) -> ChatMessageData:
    role = "assistant" if message.role == "assistant" else "user"
    return ChatMessageData(
        id=message.id,
        role=role,
        content=message.content,
        context=dict(message.context or {}),
        created_at=message.created_at,
    )


async def load_thread(
    session: AsyncSession,
    *,
    project_id: uuid.UUID,
    scan_id: uuid.UUID | None,
    user_id: uuid.UUID,
) -> ChatThread | None:
    statement = select(ChatThread).where(
        ChatThread.project_id == project_id,
        ChatThread.user_id == user_id,
    )
    if scan_id is None:
        statement = statement.where(ChatThread.scan_id.is_(None))
    else:
        statement = statement.where(ChatThread.scan_id == scan_id)
    return await session.scalar(statement)


async def load_thread_messages(
    session: AsyncSession, thread_id: uuid.UUID
) -> list[ChatMessage]:
    return list(
        (
            await session.scalars(
                select(ChatMessage)
                .where(ChatMessage.thread_id == thread_id)
                .order_by(ChatMessage.created_at, ChatMessage.id)
            )
        ).all()
    )


async def thread_to_data(
    session: AsyncSession, thread: ChatThread
) -> ChatThreadData:
    messages = await load_thread_messages(session, thread.id)
    return ChatThreadData(
        id=thread.id,
        project_id=thread.project_id,
        scan_id=thread.scan_id,
        messages=[message_to_data(item) for item in messages],
    )


def _profile_summary(project: Project, scan: Scan | None) -> str:
    profile = scan.project_profile if scan and scan.project_profile else project.profile
    if not isinstance(profile, dict):
        return "- profile: unavailable"
    parts: list[str] = []
    for key in (
        "primary_language",
        "languages",
        "frameworks",
        "package_managers",
        "databases",
        "caches",
        "deployment",
    ):
        value = profile.get(key)
        if value:
            parts.append(f"- {key}: {value}")
    return "\n".join(parts) or "- profile: unavailable"


async def _finding_context(
    session: AsyncSession,
    scan: Scan | None,
    finding_id: uuid.UUID | None,
) -> tuple[Finding | None, list[Finding]]:
    if scan is None:
        return None, []
    selected = None
    if finding_id is not None:
        selected = await session.scalar(
            select(Finding).where(
                Finding.id == finding_id,
                Finding.scan_id == scan.id,
            )
        )
    findings = list(
        (
            await session.scalars(
                select(Finding)
                .where(Finding.scan_id == scan.id)
                .order_by(Finding.created_at, Finding.id)
                .limit(MAX_FINDINGS_IN_CONTEXT)
            )
        ).all()
    )
    return selected, findings


def _finding_text(finding: Finding) -> str:
    location = finding.file_path or "project"
    if finding.line_start:
        location += f":{finding.line_start}"
    return (
        f"- [{finding.severity}/{finding.confidence}] {finding.title}\n"
        f"  category={finding.category} rule={finding.rule_id} "
        f"source={finding.source_tool}/{finding.source_agent or '-'}\n"
        f"  location={location} status={finding.status}\n"
        f"  evidence={finding.evidence or '-'}\n"
        f"  impact={finding.impact or '-'}\n"
        f"  recommendation={finding.recommended_action or '-'}"
    )


def _build_prompts(
    *,
    project: Project,
    scan: Scan | None,
    selected: Finding | None,
    findings: list[Finding],
    history: list[ChatMessage],
    question: str,
) -> tuple[str, str]:
    system_prompt = """You are ShipShape AI, a senior software engineering reviewer.
Answer the user's question about the current project using only the supplied
project snapshot and findings. Be concrete, concise, and evidence-oriented.
Distinguish confirmed deterministic findings from AI/inferred observations.
Never claim that code was executed, tests passed, or a fix was applied unless
the context says so. Do not invent files, line numbers, vulnerabilities, or
commands. If the context is insufficient, say what is missing. Do not output
secrets or credentials. Respond in the user's language; default to Chinese.
"""
    context_lines = [
        f"Project: {project.name}",
        f"Description: {project.description or '-'}",
        _profile_summary(project, scan),
        f"Scan status: {scan.status if scan else 'not scanned'}",
        f"Scan id: {scan.id if scan else '-'}",
    ]
    if findings:
        context_lines.append("\nOpen findings (bounded sample):")
        context_lines.extend(_finding_text(item) for item in findings)
    if selected is not None:
        context_lines.append("\nSelected finding:")
        context_lines.append(_finding_text(selected))
    if history:
        context_lines.append("\nRecent conversation:")
        for item in history[-MAX_HISTORY_MESSAGES:]:
            role = "assistant" if item.role == "assistant" else "user"
            context_lines.append(f"{role}: {item.content[:1500]}")
    context_lines.append(f"\nUser question:\n{question}")
    return system_prompt, "\n".join(context_lines)[:24000]


async def ask(
    session: AsyncSession,
    *,
    project: Project,
    scan: Scan | None,
    finding_id: uuid.UUID | None,
    user_id: uuid.UUID,
    question: str,
    provider: LLMProvider | None,
) -> ChatThreadData:
    if provider is None:
        raise ServiceUnavailableError(
            "AI 对话未启用；请管理员配置 LLM provider。",
            code="ai_unavailable",
        )

    thread = await load_thread(
        session,
        project_id=project.id,
        scan_id=scan.id if scan else None,
        user_id=user_id,
    )
    if thread is None:
        thread = ChatThread(
            project_id=project.id,
            scan_id=scan.id if scan else None,
            user_id=user_id,
        )
        session.add(thread)
        await session.flush()

    selected, findings = await _finding_context(session, scan, finding_id)
    if finding_id is not None and selected is None:
        raise AppError(
            "选中的 Finding 不属于当前扫描。",
            status_code=404,
            code="finding_not_found",
        )
    history = await load_thread_messages(session, thread.id)
    system_prompt, user_prompt = _build_prompts(
        project=project,
        scan=scan,
        selected=selected,
        findings=findings,
        history=history,
        question=question,
    )
    try:
        result = await provider.generate_text(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )
    except LLMProviderError as exc:
        raise AppError(
            "AI 服务暂时不可用，请稍后重试。",
            status_code=502,
            code="ai_provider_error",
        ) from exc

    context: dict[str, Any] = {
        "scan_id": str(scan.id) if scan else None,
        "finding_id": str(finding_id) if finding_id else None,
    }
    now = datetime.now(UTC)
    user_message = ChatMessage(
        thread_id=thread.id,
        role="user",
        content=question,
        context=context,
        created_at=now,
    )
    assistant_message = ChatMessage(
        thread_id=thread.id,
        role="assistant",
        content=result.text[:12000],
        context={
            **context,
            "provider": result.provider,
            "model": result.model,
        },
        created_at=now + timedelta(microseconds=1),
    )
    session.add_all([user_message, assistant_message])
    thread.updated_at = func.now()
    await session.commit()
    return await thread_to_data(session, thread)
