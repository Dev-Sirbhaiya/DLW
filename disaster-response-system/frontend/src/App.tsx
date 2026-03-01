import React, { useEffect } from 'react'
import { Dashboard } from './components/layout/Dashboard'
import { useWebSocket } from './hooks/useWebSocket'
import { connect } from './services/wsClient'

export default function App() {
  useWebSocket()

  return <Dashboard />
}
