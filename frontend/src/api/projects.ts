import { ApiError, requestForm, requestJson } from './client'
import type { ApiEnvelope } from '../types/system'
import type {
  ArchitectureRuleData,
  ArchitectureRuleUpdate,
  ProjectDetail,
  ProjectListData,
} from '../types/project'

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

export async function fetchProjects(
  limit: number,
  offset: number,
): Promise<ProjectListData> {
  const envelope = await requestJson<ApiEnvelope<ProjectListData>>(
    `/api/v1/projects?limit=${limit}&offset=${offset}`,
  )
  return unwrap(envelope)
}

export async function fetchProject(projectId: string): Promise<ProjectDetail> {
  const envelope = await requestJson<ApiEnvelope<ProjectDetail>>(
    `/api/v1/projects/${encodeURIComponent(projectId)}`,
  )
  return unwrap(envelope)
}

export interface UploadProjectInput {
  name: string
  description: string
  file: File
}

export async function uploadProject(input: UploadProjectInput): Promise<ProjectDetail> {
  const form = new FormData()
  form.append('name', input.name.trim())
  const description = input.description.trim()
  if (description) form.append('description', description)
  form.append('archive', input.file)

  const envelope = await requestForm<ApiEnvelope<ProjectDetail>>(
    '/api/v1/projects',
    form,
  )
  return unwrap(envelope)
}

export async function fetchArchitectureRules(
  projectId: string,
): Promise<ArchitectureRuleData> {
  const envelope = await requestJson<ApiEnvelope<ArchitectureRuleData>>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/architecture-rules`,
  )
  return unwrap(envelope)
}

export async function saveArchitectureRules(
  projectId: string,
  payload: ArchitectureRuleUpdate,
): Promise<ArchitectureRuleData> {
  const envelope = await requestJson<ApiEnvelope<ArchitectureRuleData>>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/architecture-rules`,
    { method: 'PUT', body: JSON.stringify(payload), headers: { 'Content-Type': 'application/json' } },
  )
  return unwrap(envelope)
}

export async function confirmArchitectureRules(
  projectId: string,
): Promise<ArchitectureRuleData> {
  const envelope = await requestJson<ApiEnvelope<ArchitectureRuleData>>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/architecture-rules/confirm`,
    { method: 'POST' },
  )
  return unwrap(envelope)
}
