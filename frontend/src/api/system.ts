import { ApiError, requestJson } from './client'
import type { ApiEnvelope, SystemInfo } from '../types/system'

export async function fetchSystemInfo(): Promise<SystemInfo> {
  const envelope = await requestJson<ApiEnvelope<SystemInfo>>('/api/v1/system/info')
  if (!envelope.success || !envelope.data) {
    throw new ApiError(
      envelope.error?.message ?? '系统信息不可用',
      200,
      envelope.error?.code ?? 'invalid_envelope',
    )
  }
  return envelope.data
}
