import React from 'react'
import type { NodeInfo } from '../../types/scene'

export function NodeStatusBadge({ node }: { node: NodeInfo }) {
  const colors: Record<string, string> = {
    connected: 'bg-blue-900 text-blue-300 border-blue-700',
    calibrating: 'bg-yellow-900 text-yellow-300 border-yellow-700',
    active: 'bg-green-900 text-green-300 border-green-700',
    offline: 'bg-red-900 text-red-400 border-red-700',
  }
  const cls = colors[node.status] ?? 'bg-slate-800 text-slate-400 border-slate-600'

  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs border ${cls}`}>
      <span className={`w-1.5 h-1.5 rounded-full ${
        node.status === 'active' ? 'bg-green-400' :
        node.status === 'calibrating' ? 'bg-yellow-400 animate-pulse' :
        node.status === 'connected' ? 'bg-blue-400' : 'bg-red-500'
      }`} />
      N{node.node_id}
    </span>
  )
}
