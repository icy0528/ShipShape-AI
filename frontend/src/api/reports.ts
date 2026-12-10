import { apiUrl, requestJson } from './client'
import type { ApiEnvelope } from '../types/system'
import type {
  ArchitectureBlueprint,
  ReportData,
} from '../types/report'

function unwrap<T>(envelope: ApiEnvelope<T>): T {
  if (!envelope.success || envelope.data === null) {
    throw new Error(envelope.error?.message ?? '报告响应格式不正确')
  }
  return envelope.data
}

export async function fetchReport(scanId: string): Promise<ReportData> {
  const envelope = await requestJson<ApiEnvelope<ReportData>>(
    `/api/v1/scans/${encodeURIComponent(scanId)}/report`,
  )
  return unwrap(envelope)
}

export async function fetchBlueprint(
  scanId: string,
): Promise<ArchitectureBlueprint> {
  const envelope = await requestJson<ApiEnvelope<ArchitectureBlueprint>>(
    `/api/v1/scans/${encodeURIComponent(scanId)}/blueprint`,
  )
  return unwrap(envelope)
}

export async function generateBlueprint(
  scanId: string,
): Promise<ArchitectureBlueprint> {
  const envelope = await requestJson<ApiEnvelope<ArchitectureBlueprint>>(
    `/api/v1/scans/${encodeURIComponent(scanId)}/blueprint`,
    { method: 'POST' },
  )
  return unwrap(envelope)
}

export type ReportDownloadFormat = 'md' | 'json' | 'sarif' | 'patch' | 'sbom'

export async function downloadReport(
  scanId: string,
  format: ReportDownloadFormat,
): Promise<void> {
  const path =
    format === 'patch'
      ? 'fix.patch'
      : format === 'sbom'
        ? 'sbom'
        : `report.${format}`
  const response = await fetch(
    apiUrl(`/api/v1/scans/${encodeURIComponent(scanId)}/${path}`),
    { credentials: 'include' },
  )
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    if (response.status === 401) window.dispatchEvent(new Event('shipshape:unauthorized'))
    throw new Error(payload?.error?.message ?? `下载失败（HTTP ${response.status}）`)
  }
  const blob = await response.blob()
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  const suffix = format === 'sbom' ? 'cdx.json' : format
  anchor.download = `shipshape-scan-${scanId.slice(0, 8)}.${suffix}`
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  URL.revokeObjectURL(url)
}
