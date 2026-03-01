import { useEffect } from 'react'
import { connect, disconnect } from '../services/wsClient'

export function useWebSocket() {
  useEffect(() => {
    connect()
    return () => {
      // Don't disconnect on unmount — keep alive for app lifetime
    }
  }, [])
}
