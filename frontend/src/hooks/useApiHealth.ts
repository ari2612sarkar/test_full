import { useEffect, useState } from 'react'

import { fetchHealth } from '../services/apiClient'

export type HealthStatus = 'checking' | 'online' | 'offline'

const POLL_INTERVAL_MS = 60_000

/** Polls the backend health endpoint; reflects real reachability only. */
export function useApiHealth(): HealthStatus {
  const [status, setStatus] = useState<HealthStatus>('checking')

  useEffect(() => {
    let cancelled = false
    let controller = new AbortController()

    const check = () => {
      controller.abort()
      controller = new AbortController()
      fetchHealth(controller.signal)
        .then(() => !cancelled && setStatus('online'))
        .catch(() => !cancelled && !controller.signal.aborted && setStatus('offline'))
    }

    check()
    const timer = window.setInterval(check, POLL_INTERVAL_MS)
    return () => {
      cancelled = true
      controller.abort()
      window.clearInterval(timer)
    }
  }, [])

  return status
}
