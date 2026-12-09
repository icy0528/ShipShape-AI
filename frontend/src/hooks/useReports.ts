import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  fetchBlueprint,
  fetchReport,
  generateBlueprint,
} from '../api/reports'

export function useReport(scanId: string | undefined) {
  return useQuery({
    queryKey: ['report', scanId],
    queryFn: () => fetchReport(scanId as string),
    enabled: Boolean(scanId),
    staleTime: 10_000,
  })
}

export function useBlueprint(scanId: string | undefined) {
  return useQuery({
    queryKey: ['blueprint', scanId],
    queryFn: () => fetchBlueprint(scanId as string),
    enabled: Boolean(scanId),
    staleTime: 10_000,
  })
}

export function useGenerateBlueprint(scanId: string | undefined) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => generateBlueprint(scanId as string),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['report', scanId] })
      void queryClient.invalidateQueries({ queryKey: ['blueprint', scanId] })
    },
  })
}
