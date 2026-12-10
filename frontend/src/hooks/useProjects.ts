import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { ApiError } from '../api/client'
import {
  confirmArchitectureRules,
  fetchArchitectureRules,
  fetchProject,
  fetchProjects,
  saveArchitectureRules,
  uploadProject,
  type UploadProjectInput,
} from '../api/projects'
import type { ArchitectureRuleUpdate } from '../types/project'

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

export function useArchitectureRules(projectId: string | undefined) {
  return useQuery({
    queryKey: ['architecture-rules', projectId],
    queryFn: () => fetchArchitectureRules(projectId as string),
    enabled: Boolean(projectId),
    staleTime: 10_000,
  })
}

export function useSaveArchitectureRules(projectId: string | undefined) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: ArchitectureRuleUpdate) =>
      saveArchitectureRules(projectId as string, payload),
    onSuccess: (data) => {
      queryClient.setQueryData(['architecture-rules', projectId], data)
      void queryClient.invalidateQueries({
        queryKey: ['architecture-rules', projectId],
      })
    },
  })
}

export function useConfirmArchitectureRules(projectId: string | undefined) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => confirmArchitectureRules(projectId as string),
    onSuccess: (data) => {
      queryClient.setQueryData(['architecture-rules', projectId], data)
      void queryClient.invalidateQueries({
        queryKey: ['architecture-rules', projectId],
      })
    },
  })
}
