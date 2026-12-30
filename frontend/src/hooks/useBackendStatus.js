import { useEffect, useState } from 'react'
import { getHealth } from '../services/api.js'

const POLL_INTERVAL_MS = 10000

/** Polls GET /health. Returns 'checking', 'connected' or 'disconnected'. */
export function useBackendStatus() {
  const [status, setStatus] = useState('checking')

  useEffect(() => {
    let active = true
    let timer

    async function check() {
      let next = 'disconnected'
      try {
        const health = await getHealth()
        if (health.status === 'healthy') next = 'connected'
      } catch {
        // Any failure (network, timeout, HTTP error) means disconnected.
      }
      if (!active) return
      setStatus(next)
      timer = setTimeout(check, POLL_INTERVAL_MS)
    }

    check()
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [])

  return status
}
