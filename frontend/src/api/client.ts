import type { RequestResult } from '../types/health'
import type { ApiEnvelope } from '../types/system'

const REQUEST_TIMEOUT_MS = 8000
const UPLOAD_TIMEOUT_MS = 120_000
const API_BASE = import.meta.env.VITE_API_BASE_URL ?? ''

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly requestId: string | null

  constructor(
    message: string,
    status: number,
    code = 'request_failed',
    requestId: string | null = null,
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.requestId = requestId
  }
}

export interface RequestJsonOptions {
  method?: string
  body?: BodyInit | null
  headers?: Record<string, string>
  timeoutMs?: number
}

function buildUrl(path: string): string {
  return `${API_BASE}${path}`
}

export function apiUrl(path: string): string {
  return buildUrl(path)
}

async function readJson(response: Response): Promise<unknown> {
  const text = await response.text()
  if (!text) return null
  try {
    return JSON.parse(text) as unknown
  } catch {
    return null
  }
}

function errorMessage(response: Response, payload: unknown): string {
  const envelope = payload as ApiEnvelope<unknown> | null
  if (envelope?.error?.message) return envelope.error.message
  return `请求失败（HTTP ${response.status}）`
}

export async function requestJson<T>(
  path: string,
  options: RequestJsonOptions = {},
): Promise<T> {
  const controller = new AbortController()
  const timeout = options.timeoutMs ?? REQUEST_TIMEOUT_MS
  const timer = window.setTimeout(() => controller.abort(), timeout)
  try {
    const response = await fetch(buildUrl(path), {
      method: options.method ?? 'GET',
      body: options.body ?? null,
      headers: { Accept: 'application/json', ...options.headers },
      credentials: 'include',
      signal: controller.signal,
    })
    const payload = await readJson(response)
    if (response.status === 401) {
      window.dispatchEvent(new Event('shipshape:unauthorized'))
    }
    if (!response.ok) {
      const envelope = payload as ApiEnvelope<unknown> | null
      throw new ApiError(
        errorMessage(response, payload),
        response.status,
        envelope?.error?.code ?? 'http_error',
        envelope?.meta?.request_id ?? null,
      )
    }
    return payload as T
  } catch (error) {
    if (error instanceof ApiError) throw error
    if (error instanceof DOMException && error.name === 'AbortError') {
      console.error('请求超时', path)
      throw new ApiError('请求超时，请确认后端服务正在运行。', 0, 'timeout')
    }
    console.error('无法连接后端', path, error)
    throw new ApiError('无法连接到后端服务，请检查 API 是否启动。', 0, 'network_error')
  } finally {
    window.clearTimeout(timer)
  }
}

/**
 * Multipart helper. The browser sets the boundary; do not set Content-Type.
 */
export function requestForm<T>(path: string, form: FormData): Promise<T> {
  return requestJson<T>(path, {
    method: 'POST',
    body: form,
    timeoutMs: UPLOAD_TIMEOUT_MS,
  })
}

/**
 * Probe helper: HTTP 503 still carries a meaningful JSON body, so the parsed
 * payload is preserved and the caller decides how to present it.
 */
export async function fetchResult<T>(path: string): Promise<RequestResult<T>> {
  const controller = new AbortController()
  const timer = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS)
  try {
    const response = await fetch(buildUrl(path), {
      headers: { Accept: 'application/json' },
      signal: controller.signal,
    })
    const payload = await readJson(response)
    if (!response.ok) {
      return {
        ok: false,
        status: response.status,
        data: (payload as T | null) ?? null,
        error: errorMessage(response, payload),
      }
    }
    return { ok: true, status: response.status, data: payload as T, error: null }
  } catch (error) {
    const isAbort = error instanceof DOMException && error.name === 'AbortError'
    console.error('健康检查请求失败', path, error)
    return {
      ok: false,
      status: 0,
      data: null,
      error: isAbort ? '探测请求超时' : '无法连接到后端服务',
    }
  } finally {
    window.clearTimeout(timer)
  }
}
