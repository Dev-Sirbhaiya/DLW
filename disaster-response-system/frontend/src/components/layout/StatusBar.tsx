import React from 'react'
import { useSceneStore } from '../../store/sceneStore'
import { useWSStore } from '../../store/wsStore'

export function StatusBar() {
  const nodes = useSceneStore((s) => s.nodes)
  const obstructions = useSceneStore((s) => s.obstructions.filter((z) => z.confirmed))
  const humans = useSceneStore((s) => s.humans)
  const connected = useWSStore((s) => s.connected)
  const reconnecting = useWSStore((s) => s.reconnecting)

  const nodeList = Object.values(nodes)

  return (
    <footer className="flex items-center gap-4 px-4 py-1.5 bg-navy-800 border-t border-navy-600 text-xs text-slate-400 shrink-0">
      {/* Server connection */}
      <div className="flex items-center gap-1.5">
        <div
          className={`w-2 h-2 rounded-full ${
            connected ? 'bg-green-500' : reconnecting ? 'bg-yellow-500 animate-pulse' : 'bg-red-500'
          }`}
        />
        <span>{connected ? 'Server Connected' : reconnecting ? 'Reconnecting...' : 'Disconnected'}</span>
      </div>

      <div className="w-px h-4 bg-navy-600" />

      {/* ESP32 nodes */}
      <div className="flex items-center gap-2">
        <span>Nodes:</span>
        {nodeList.length === 0 ? (
          <span className="text-slate-500">none connected</span>
        ) : (
          nodeList.map((n) => (
            <span
              key={n.node_id}
              className={`px-1.5 py-0.5 rounded text-xs font-mono ${
                n.status === 'active' ? 'bg-green-900 text-green-300' :
                n.status === 'calibrating' ? 'bg-yellow-900 text-yellow-300' :
                n.status === 'connected' ? 'bg-blue-900 text-blue-300' :
                'bg-red-900 text-red-400'
              }`}
              title={`${n.ip} — ${n.baseline_quality}`}
            >
              N{n.node_id}
            </span>
          ))
        )}
      </div>

      <div className="w-px h-4 bg-navy-600" />

      {/* Detection counts */}
      {obstructions.length > 0 && (
        <span className="text-red-400">
          {obstructions.length} obstruction{obstructions.length !== 1 ? 's' : ''}
        </span>
      )}
      {humans.length > 0 && (
        <span className="text-orange-400">
          {humans.length} person{humans.length !== 1 ? 's' : ''} detected
        </span>
      )}
      {obstructions.length === 0 && humans.length === 0 && (
        <span className="text-slate-500">No detections</span>
      )}
    </footer>
  )
}
