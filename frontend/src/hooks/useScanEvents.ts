import { useEffect, useRef, useState } from 'react'

import { apiUrl } from '../api/client'

export interface ScanStreamEvent {
  id: number
  scan_id: string
  event_type: string
  timestamp: string
  stage: string
  status: string
  safe_summary: string
  payload: Record<string, unknown>
}

const EVENT_NAMES = [
  'scan.created',
  'scan.stage_started',
  'scan.stage_completed',
  'scan.finding_created',
  'scan.approval_required',
  'scan.patch_applied',
  'scan.verification_completed',
  'scan.completed',
  'scan.blocked',
  'scan.failed',
] as const

const TERMINAL = new Set(['scan.completed', 'scan.blocked', 'scan.failed'])

export function useScanEvents(
  scanId: string | undefined,
  active: boolean,
  onEvent: (event: ScanStreamEvent) => void,
) {
  const [connected, setConnected] = useState(false)
  const [lastEvent, setLastEvent] = useState<ScanStreamEvent | null>(null)
  const callbackRef = useRef(onEvent)
  callbackRef.current = onEvent

  useEffect(() => {
    if (!active || !scanId || typeof EventSource === 'undefined') {
      setConnected(false)
      return
    }
    const source = new EventSource(
      apiUrl(`/api/v1/scans/${encodeURIComponent(scanId)}/events`),
    )

    const handle = (message: MessageEvent<string>) => {
      try {
        const event = JSON.parse(message.data) as ScanStreamEvent
        setLastEvent(event)
        callbackRef.current(event)
        if (TERMINAL.has(event.event_type)) {
          source.close()
          setConnected(false)
        }
      } catch (error) {
        console.error('无法解析扫描事件', error)
      }
    }

    source.onopen = () => setConnected(true)
    source.onerror = () => setConnected(false)
    for (const name of EVENT_NAMES) source.addEventListener(name, handle)

    return () => {
      for (const name of EVENT_NAMES) source.removeEventListener(name, handle)
      source.close()
      setConnected(false)
    }
  }, [scanId, active])

  return { connected, lastEvent }
}
