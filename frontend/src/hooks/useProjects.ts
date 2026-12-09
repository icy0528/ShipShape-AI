import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { ApiError } from '../api/client'
import {
  fetchProject,
  fetchProjects,
  uploadProject,
  type UploadProjectInput,
} from '../api/projects'

export function useProjects(limit: number, offset: number) {
  return useQuery({
    queryKey: ['projects', { limit, offset }],
    queryFn: () => fetchProjects(limit, offset),
    placeholderData: (previous) => previous,
    staleTime: 10_000,
  })
}

export function useProject(projectId: string | undefined) {
  return useQuery({
    queryKey: ['projects', projectId],
    queryFn: () => fetchProject(projectId as string),
    enabled: Boolean(projectId),
    retry: (failureCount, error) =>
      !(error instanceof ApiError && error.status === 404) && failureCount < 1,
  })
}

export function useUploadProject() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (input: UploadProjectInput) => uploadProject(input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['projects'] })
    },
  })
}
