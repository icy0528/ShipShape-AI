export type CapabilityStatus = 'available' | 'planned' | 'restricted'
export type PhaseStatus = 'completed' | 'in_progress' | 'planned'

export interface Capability {
  key: string
  label: string
  status: CapabilityStatus
  phase: string
  description: string
}

export interface RoadmapPhase {
  phase: string
  title: string
  status: PhaseStatus
}

export interface SystemInfo {
  service: string
  version: string
  environment: string
  phase: string
  api_prefix: string
  database_driver: string
  ai_analysis_enabled: boolean
  llm_provider: string | null
  llm_model: string | null
  capabilities: Capability[]
  limitations: string[]
  roadmap: RoadmapPhase[]
}

export interface ApiErrorBody {
  code: string
  message: string
  details: Array<Record<string, unknown>> | null
}

export interface ApiEnvelope<T> {
  success: boolean
  data: T | null
  error: ApiErrorBody | null
  meta: { request_id: string | null }
}
