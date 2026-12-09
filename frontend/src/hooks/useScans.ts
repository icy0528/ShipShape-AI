import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  createProjectScan,
  decideApproval,
  fetchApprovals,
  fetchFindings,
  fetchPatches,
  fetchProjectScans,
  fetchRemediationPlan,
  fetchScan,
  fetchScanApprovals,
  fetchScanDiff,
  fetchScans,
  fetchScannerTools,
  fetchVerification,
  generateRemediationPlan,
  resumeScan,
} from '../api/scans'
import type {
  ApprovalDecision,
  FindingFilters,
  ScanDetail,
} from '../types/scan'

export function useScans(
  limit: number,
  offset: number,
  filters: { projectId?: string; status?: string } = {},
) {
  return useQuery({
    queryKey: ['scans', { limit, offset, ...filters }],
    queryFn: () => fetchScans(limit, offset, filters),
    placeholderData: (previous) => previous,
    staleTime: 5_000,
  })
}

export function useScanDiff(
  scanId: string | undefined,
  againstScanId: string | undefined,
) {
  return useQuery({
    queryKey: ['scan-diff', scanId, againstScanId],
    queryFn: () => fetchScanDiff(scanId as string, againstScanId as string),
    enabled: Boolean(scanId && againstScanId && scanId !== againstScanId),
    staleTime: 10_000,
  })
}

export function useProjectScans(projectId: string | undefined, limit = 5) {
  return useQuery({
    queryKey: ['project-scans', projectId, { limit }],
    queryFn: () => fetchProjectScans(projectId as string, limit, 0),
    enabled: Boolean(projectId),
    staleTime: 5_000,
  })
}

export function useScan(scanId: string | undefined) {
  return useQuery({
    queryKey: ['scan', scanId],
    queryFn: () => fetchScan(scanId as string),
    enabled: Boolean(scanId),
    refetchInterval: (query) => {
      const scan = query.state.data as ScanDetail | undefined
      if (!scan) return false
      return scan.status === 'queued' || scan.status === 'running' ? 2_000 : false
    },
    staleTime: 0,
  })
}

export function useFindings(
  scanId: string | undefined,
  filters: FindingFilters,
  limit: number,
  offset: number,
  active: boolean,
  scanStatus?: string,
) {
  return useQuery({
    queryKey: ['findings', scanId, filters, { limit, offset, scanStatus }],
    queryFn: () =>
      fetchFindings(scanId as string, {
        severity: filters.severity,
        category: filters.category,
        status: filters.status,
        limit,
        offset,
      }),
    enabled: Boolean(scanId),
    placeholderData: (previous) => previous,
    refetchInterval: active ? 3_000 : false,
    staleTime: active ? 0 : 10_000,
  })
}

export function useCreateScan(projectId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => createProjectScan(projectId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['scans'] })
      void queryClient.invalidateQueries({ queryKey: ['project-scans', projectId] })
      void queryClient.invalidateQueries({ queryKey: ['projects'] })
    },
  })
}

export function useScannerTools() {
  return useQuery({
    queryKey: ['scanners'],
    queryFn: fetchScannerTools,
    staleTime: 60_000,
    retry: 1,
  })
}

export function useRemediationPlan(scanId: string | undefined) {
  return useQuery({
    queryKey: ['remediation-plan', scanId],
    queryFn: () => fetchRemediationPlan(scanId as string),
    enabled: Boolean(scanId),
    staleTime: 10_000,
  })
}

export function useGeneratePlan(scanId: string | undefined) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => generateRemediationPlan(scanId as string),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['remediation-plan', scanId] })
      void queryClient.invalidateQueries({ queryKey: ['scan', scanId] })
      void queryClient.invalidateQueries({ queryKey: ['approvals', scanId] })
      void queryClient.invalidateQueries({ queryKey: ['approvals'] })
    },
  })
}

export function useApprovals(status?: string) {
  return useQuery({
    queryKey: ['approvals', status ?? 'all'],
    queryFn: () => fetchApprovals(status),
    staleTime: 5_000,
  })
}

export function useScanApprovals(scanId: string | undefined) {
  return useQuery({
    queryKey: ['approvals', scanId],
    queryFn: () => fetchScanApprovals(scanId as string),
    enabled: Boolean(scanId),
    staleTime: 5_000,
  })
}

export function useDecideApproval(scanId?: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({
      approvalId,
      decision,
      reason,
    }: {
      approvalId: string
      decision: ApprovalDecision
      reason?: string
    }) => decideApproval(approvalId, decision, reason),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['approvals'] })
      if (scanId) {
        void queryClient.invalidateQueries({ queryKey: ['approvals', scanId] })
        void queryClient.invalidateQueries({ queryKey: ['scan', scanId] })
      }
    },
  })
}

export function useResumeScan(scanId: string | undefined) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => resumeScan(scanId as string),
    onSuccess: (detail) => {
      queryClient.setQueryData(['scan', scanId], detail)
      void queryClient.invalidateQueries({ queryKey: ['scan', scanId] })
      void queryClient.invalidateQueries({ queryKey: ['findings', scanId] })
      void queryClient.invalidateQueries({ queryKey: ['report', scanId] })
      void queryClient.invalidateQueries({ queryKey: ['approvals', scanId] })
      void queryClient.invalidateQueries({ queryKey: ['approvals'] })
      void queryClient.invalidateQueries({ queryKey: ['projects'] })
    },
  })
}

export function usePatches(scanId: string | undefined) {
  return useQuery({
    queryKey: ['patches', scanId],
    queryFn: () => fetchPatches(scanId as string),
    enabled: Boolean(scanId),
  })
}

export function useVerification(scanId: string | undefined) {
  return useQuery({
    queryKey: ['verification', scanId],
    queryFn: () => fetchVerification(scanId as string),
    enabled: Boolean(scanId),
  })
}
