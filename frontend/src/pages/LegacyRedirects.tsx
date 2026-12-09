import { Loader2 } from 'lucide-react'
import { Navigate, useLocation, useParams } from 'react-router-dom'

import { useScan } from '../hooks/useScans'

export function ToHistory() {
  const location = useLocation()
  return <Navigate to={`/history${location.search}`} replace />
}

export function ScanLegacyRedirect({ report = false }: { report?: boolean }) {
  const { scanId } = useParams<{ scanId: string }>()
  const query = useScan(scanId)
  if (query.isLoading) {
    return (
      <div className="flex min-h-60 items-center justify-center gap-2 text-sm text-mist-400">
        <Loader2 size={15} className="animate-spin text-signal-300" />
        正在定位扫描…
      </div>
    )
  }
  if (!query.data) return <Navigate to="/history" replace />
  const tab = report ? 'report' : 'overview'
  return (
    <Navigate
      to={`/projects/${query.data.project_id}?scan=${query.data.id}&tab=${tab}`}
      replace
    />
  )
}
