import { ApiError, requestJson } from './client'
import type { ApiEnvelope } from '../types/system'
import type { ChatRequest, ChatThread } from '../types/chat'

function unwrap<T>(envelope: ApiEnvelope<T>): T {
  if (!envelope.success) {
    throw new ApiError(
      envelope.error?.message ?? '对话响应格式不正确',
      200,
      envelope.error?.code ?? 'invalid_envelope',
      envelope.meta?.request_id ?? null,
    )
  }
  return envelope.data as T
}

export async function fetchChat(
  projectId: string,
  scanId?: string,
): Promise<ChatThread | null> {
  const params = scanId ? `?scan_id=${encodeURIComponent(scanId)}` : ''
  const envelope = await requestJson<ApiEnvelope<ChatThread | null>>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/chat${params}`,
  )
  if (!envelope.success) {
    throw new ApiError(
      envelope.error?.message ?? '无法加载对话',
      200,
      envelope.error?.code ?? 'invalid_envelope',
      envelope.meta?.request_id ?? null,
    )
  }
  return envelope.data
}

export async function askChat(
  projectId: string,
  input: ChatRequest,
): Promise<ChatThread> {
  const envelope = await requestJson<ApiEnvelope<ChatThread>>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/chat`,
    {
      method: 'POST',
      body: JSON.stringify(input),
      headers: { 'Content-Type': 'application/json' },
      timeoutMs: 120_000,
    },
  )
  return unwrap(envelope)
}
