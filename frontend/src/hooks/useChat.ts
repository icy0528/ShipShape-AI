import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { askChat, fetchChat } from '../api/chat'
import type { ChatRequest } from '../types/chat'

export function useChat(projectId: string | undefined, scanId?: string) {
  return useQuery({
    queryKey: ['chat', projectId, scanId ?? 'project'],
    queryFn: () => fetchChat(projectId as string, scanId),
    enabled: Boolean(projectId),
    staleTime: 5_000,
    retry: false,
  })
}

export function useAskChat(projectId: string | undefined, scanId?: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (input: ChatRequest) => askChat(projectId as string, input),
    onSuccess: (thread) => {
      queryClient.setQueryData(
        ['chat', projectId, scanId ?? 'project'],
        thread,
      )
    },
  })
}
