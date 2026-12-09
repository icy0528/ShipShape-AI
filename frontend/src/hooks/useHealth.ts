import { useQuery } from '@tanstack/react-query'

import { fetchLiveHealth, fetchReadyHealth } from '../api/health'
import { fetchSystemInfo } from '../api/system'

const POLL_INTERVAL_MS = 10_000

export function useLiveHealth(autoRefresh: boolean) {
  return useQuery({
    queryKey: ['health', 'live'],
    queryFn: fetchLiveHealth,
    refetchInterval: autoRefresh ? POLL_INTERVAL_MS : false,
    retry: 0,
    staleTime: 2_000,
  })
}

export function useReadyHealth(autoRefresh: boolean) {
  return useQuery({
    queryKey: ['health', 'ready'],
    queryFn: fetchReadyHealth,
    refetchInterval: autoRefresh ? POLL_INTERVAL_MS : false,
    retry: 0,
    staleTime: 2_000,
  })
}

export function useSystemInfo() {
  return useQuery({
    queryKey: ['system', 'info'],
    queryFn: fetchSystemInfo,
    retry: 1,
    staleTime: 30_000,
  })
}
