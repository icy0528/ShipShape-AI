import { ApiError, requestJson } from './client'
import type { StructureEvaluation } from '../types/evaluation'
import type { ApiEnvelope } from '../types/system'

function unwrap<T>(envelope: ApiEnvelope<T>): T {
  if (!envelope.success || envelope.data === null) {
    throw new ApiError(
      envelope.error?.message ?? '响应格式不正确',
      200,
      envelope.error?.code ?? 'invalid_envelope',
      envelope.meta?.request_id ?? null,
    )
  }
  return envelope.data
}

export async function fetchStructureEvaluation(): Promise<StructureEvaluation> {
  const envelope = await requestJson<ApiEnvelope<StructureEvaluation>>(
    '/api/v1/evaluation/structure',
  )
  return unwrap(envelope)
}
