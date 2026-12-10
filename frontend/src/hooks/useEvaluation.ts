import { useQuery } from '@tanstack/react-query'

import { fetchStructureEvaluation } from '../api/evaluation'

export function useStructureEvaluation() {
  return useQuery({
    queryKey: ['structure-evaluation'],
    queryFn: fetchStructureEvaluation,
    staleTime: 60_000,
  })
}
