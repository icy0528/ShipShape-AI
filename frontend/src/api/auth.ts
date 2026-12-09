import { requestJson } from './client'
import type { ApiEnvelope } from '../types/system'
import type { AuthUser, LoginResult } from '../types/auth'

function unwrap<T>(envelope: ApiEnvelope<T>): T {
  if (!envelope.success || envelope.data === null) {
    throw new Error(envelope.error?.message ?? '认证响应格式不正确')
  }
  return envelope.data
}

export async function login(
  email: string,
  password: string,
): Promise<LoginResult> {
  const envelope = await requestJson<ApiEnvelope<LoginResult>>(
    '/api/v1/auth/login',
    {
      method: 'POST',
      body: JSON.stringify({ email, password }),
      headers: { 'Content-Type': 'application/json' },
    },
  )
  return unwrap(envelope)
}

export async function fetchMe(): Promise<AuthUser> {
  const envelope = await requestJson<ApiEnvelope<AuthUser>>('/api/v1/auth/me')
  return unwrap(envelope)
}

export async function logout(): Promise<void> {
  await requestJson<ApiEnvelope<{ logged_out: boolean }>>(
    '/api/v1/auth/logout',
    { method: 'POST' },
  )
}
