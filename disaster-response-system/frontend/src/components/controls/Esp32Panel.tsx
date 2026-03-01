import React, { useState } from 'react'
import { useSceneStore } from '../../store/sceneStore'
import { api } from '../../services/api'
import type { NodeInfo } from '../../types/scene'

export function Esp32Panel() {
  const nodes = useSceneStore((s) => s.nodes)
  const nodeList = Object.values(nodes)

  return (
    <div className="space-y-2">
      {nodeList.length === 0 ? (
        <div className="text-xs text-slate-500 p-2 bg-navy-700/30 rounded border border-navy-600">
          <p className="font-medium text-slate-400 mb-1">No ESP32 nodes connected</p>
          <p>Flash firmware to ESP32-S3 nodes and connect them to the same WiFi network.</p>
          <p className="mt-1 text-slate-600">TCP server listening on port 9000</p>
        </div>
      ) : (
        nodeList.map((node) => <NodeCard key={node.node_id} node={node} />)
      )}

      {nodeList.length > 0 && (
        <button
          onClick={() => api.calibrateAll()}
          className="w-full py-1.5 bg-amber-800 hover:bg-amber-700 text-amber-100 text-xs font-bold rounded transition-colors"
        >
          ⚡ Calibrate All Nodes
        </button>
      )}
    </div>
  )
}

function NodeCard({ node }: { node: NodeInfo }) {
  const [editPos, setEditPos] = useState(false)
  const [xM, setXM] = useState(String(node.position_x))
  const [yM, setYM] = useState(String(node.position_y))
  const updateNodePosition = useSceneStore((s) => s.updateNodePosition)

  const statusColor = {
    connected: 'bg-blue-500',
    calibrating: 'bg-yellow-500 animate-pulse',
    active: 'bg-green-500',
    offline: 'bg-red-500',
  }[node.status] ?? 'bg-slate-500'

  const handleCalibrate = async () => {
    await api.calibrateNode(node.node_id)
  }

  const handleSavePos = async () => {
    const x = parseFloat(xM) || 0
    const y = parseFloat(yM) || 0
    await api.setNodePosition(node.node_id, x, y)
    updateNodePosition(node.node_id, x, y)
    setEditPos(false)
  }

  return (
    <div className="bg-navy-700/50 rounded border border-navy-600 p-2 space-y-1.5">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1.5">
          <div className={`w-2 h-2 rounded-full ${statusColor}`} />
          <span className="text-sm font-bold text-white">Node {node.node_id}</span>
        </div>
        <span className="text-xs text-slate-500">{node.ip}</span>
      </div>

      <div className="flex gap-2 text-xs text-slate-400">
        <span className="capitalize">{node.status}</span>
        <span>·</span>
        <span>{node.baseline_quality}</span>
      </div>

      <div className="flex gap-1">
        <button
          onClick={handleCalibrate}
          disabled={node.status === 'calibrating'}
          className="flex-1 py-1 bg-amber-900 hover:bg-amber-800 disabled:opacity-50 text-amber-200 text-xs rounded transition-colors"
        >
          Calibrate
        </button>
        <button
          onClick={() => setEditPos(!editPos)}
          className="flex-1 py-1 bg-navy-600 hover:bg-navy-500 text-slate-300 text-xs rounded transition-colors"
        >
          Position
        </button>
      </div>

      {editPos && (
        <div className="space-y-1">
          <p className="text-xs text-slate-500">Room position (meters):</p>
          <div className="flex gap-1">
            <input
              type="number"
              value={xM}
              onChange={(e) => setXM(e.target.value)}
              className="w-1/2 bg-navy-800 border border-navy-600 rounded px-2 py-1 text-xs text-white"
              placeholder="X (m)"
            />
            <input
              type="number"
              value={yM}
              onChange={(e) => setYM(e.target.value)}
              className="w-1/2 bg-navy-800 border border-navy-600 rounded px-2 py-1 text-xs text-white"
              placeholder="Y (m)"
            />
          </div>
          <button
            onClick={handleSavePos}
            className="w-full py-1 bg-blue-700 hover:bg-blue-600 text-white text-xs rounded"
          >
            Save Position
          </button>
        </div>
      )}

      <div className="text-xs text-slate-600">
        Position: ({node.position_x.toFixed(1)}, {node.position_y.toFixed(1)}) m
      </div>
    </div>
  )
}
