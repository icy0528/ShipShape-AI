import { ApiError, requestJson } from './client'
import type { ApiEnvelope } from '../types/system'
import type {
  Approval,
  ApprovalDecision,
  FindingCategory,
  FindingsData,
  FindingStatus,
  PatchRecord,
  RemediationPlan,
  ScanDetail,
  ScanListData,
  ScannerToolsData,
  Severity,
  Verification,
} from '../types/scan'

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

export async function createProjectScan(projectId: string): Promise<ScanDetail> {
  const envelope = await requestJson<ApiEnvelope<ScanDetail>>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/scans`,
    { method: 'POST' },
  )
  return unwrap(envelope)
}

export interface ScanListQuery {
  limit: number
  offset: number
  projectId?: string
  status?: string
}

export async function fetchScans(
  limit: number,
  offset: number,
  filters: { projectId?: string; status?: string } = {},
): Promise<ScanListData> {
  const params = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  })
  if (filters.projectId) params.set('project_id', filters.projectId)
  if (filters.status) params.set('status', filters.status)
  const envelope = await requestJson<ApiEnvelope<ScanListData>>(
    `/api/v1/scans?${params.toString()}`,
  )
  return unwrap(envelope)
}

export async function fetchScanDiff(
  scanId: string,
  againstScanId: string,
): Promise<import('../types/report').RiskDiff> {
  const envelope = await requestJson<
    ApiEnvelope<import('../types/report').RiskDiff>
  >(
    `/api/v1/scans/${encodeURIComponent(scanId)}/diff?against_scan_id=${encodeURIComponent(againstScanId)}`,
  )
  return unwrap(envelope)
}

export async function fetchProjectScans(
  projectId: string,
  limit: number,
  offset: number,
): Promise<ScanListData> {
  const envelope = await requestJson<ApiEnvelope<ScanListData>>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/scans?limit=${limit}&offset=${offset}`,
  )
  return unwrap(envelope)
}

export async function fetchScan(scanId: string): Promise<ScanDetail> {
  const envelope = await requestJson<ApiEnvelope<ScanDetail>>(
    `/api/v1/scans/${encodeURIComponent(scanId)}`,
  )
  return unwrap(envelope)
}

export interface FindingQuery {
  severity: Severity | 'all'
  category: FindingCategory | 'all'
  status: FindingStatus | 'all'
  limit: number
  offset: number
}

export async function fetchFindings(
  scanId: string,
  query: FindingQuery,
): Promise<FindingsData> {
  const params = new URLSearchParams({
    limit: String(query.limit),
    offset: String(query.offset),
  })
  if (query.severity !== 'all') params.set('severity', query.severity)
  if (query.category !== 'all') params.set('category', query.category)
  if (query.status !== 'all') params.set('status', query.status)

  const envelope = await requestJson<ApiEnvelope<FindingsData>>(
    `/api/v1/scans/${encodeURIComponent(scanId)}/findings?${params.toString()}`,
  )
  return unwrap(envelope)
}

export async function fetchScannerTools(): Promise<ScannerToolsData> {
  const envelope = await requestJson<ApiEnvelope<ScannerToolsData>>(
    '/api/v1/system/scanners',
  )
  return unwrap(envelope)
}

export async function fetchRemediationPlan(
  scanId: string,
): Promise<RemediationPlan | null> {
  const envelope = await requestJson<ApiEnvelope<RemediationPlan | null>>(
    `/api/v1/scans/${encodeURIComponent(scanId)}/remediation-plan`,
  )
  if (!envelope.success) {
    throw new ApiError(
      envelope.error?.message ?? '无法加载修复计划',
      200,
      envelope.error?.code ?? 'invalid_envelope',
      envelope.meta?.request_id ?? null,
    )
  }
  return envelope.data
}

export async function generateRemediationPlan(
  scanId: string,
): Promise<RemediationPlan> {
  const envelope = await requestJson<ApiEnvelope<RemediationPlan>>(
    `/api/v1/scans/${encodeURIComponent(scanId)}/remediation-plan`,
    { method: 'POST' },
  )
  return unwrap(envelope)
}

export async function fetchScanApprovals(scanId: string): Promise<Approval[]> {
  const envelope = await requestJson<ApiEnvelope<Approval[]>>(
    `/api/v1/scans/${encodeURIComponent(scanId)}/approvals`,
  )
  return unwrap(envelope)
}

export async function fetchApprovals(status?: string): Promise<Approval[]> {
  const query = status ? `?status=${encodeURIComponent(status)}` : ''
  const envelope = await requestJson<ApiEnvelope<Approval[]>>(
    `/api/v1/approvals${query}`,
  )
  return unwrap(envelope)
}

export async function decideApproval(
  approvalId: string,
  decision: ApprovalDecision,
  reason?: string,
): Promise<Approval> {
  const envelope = await requestJson<ApiEnvelope<Approval>>(
    `/api/v1/approvals/${encodeURIComponent(approvalId)}/decision`,
    {
      method: 'POST',
      body: JSON.stringify({
        decision,
        reason: reason ?? null,
      }),
      headers: { 'Content-Type': 'application/json' },
    },
  )
  return unwrap(envelope)
}

export async function resumeScan(scanId: string): Promise<ScanDetail> {
  const envelope = await requestJson<ApiEnvelope<ScanDetail>>(
    `/api/v1/scans/${encodeURIComponent(scanId)}/resume`,
    { method: 'POST' },
  )
  return unwrap(envelope)
}

export async function fetchPatches(scanId: string): Promise<PatchRecord[]> {
  const envelope = await requestJson<ApiEnvelope<PatchRecord[]>>(
    `/api/v1/scans/${encodeURIComponent(scanId)}/patches`,
  )
  return unwrap(envelope)
}

export async function fetchVerification(
  scanId: string,
): Promise<Verification[]> {
  const envelope = await requestJson<ApiEnvelope<Verification[]>>(
    `/api/v1/scans/${encodeURIComponent(scanId)}/verification`,
  )
  return unwrap(envelope)
}
