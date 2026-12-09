export type CheckStatus = 'ok' | 'degraded' | 'unavailable'
export type OverallStatus = 'ready' | 'degraded' | 'unavailable'

export interface DependencyCheck {
  name: string
  status: CheckStatus
  latency_ms: number | null
  summary: string
  error: string | null
}

export interface LiveHealth {
  status: 'alive'
  service: string
  version: string
  environment: string
  phase: string
  timestamp: string
  request_id: string
}

export interface ReadyHealth {
  status: OverallStatus
  service: string
  version: string
  environment: string
  phase: string
  timestamp: string
  duration_ms: number
  ai_analysis_enabled: boolean
  schema_revision: string | null
  checks: DependencyCheck[]
}

export interface RequestResult<T> {
  ok: boolean
  status: number
  data: T | null
  error: string | null
}
