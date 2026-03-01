import React, { useState } from 'react'
import { Sidebar } from './Sidebar'
import { StatusBar } from './StatusBar'
import { ThreeViewer } from '../viewer/ThreeViewer'
import { FloorPlanView } from '../viewer/FloorPlanView'
import { AlertBanner } from '../ui/AlertBanner'
import { useSceneStore } from '../../store/sceneStore'

export function Dashboard() {
  const viewMode = useSceneStore((s) => s.viewMode)
  const mode = useSceneStore((s) => s.mode)
  const [sidebarOpen, setSidebarOpen] = useState(true)

  return (
    <div className="flex flex-col h-screen w-screen overflow-hidden bg-navy-900">
      {/* Top header */}
      <header className="flex items-center justify-between px-4 py-2 bg-navy-800 border-b border-navy-600 shrink-0">
        <div className="flex items-center gap-3">
          <button
            onClick={() => setSidebarOpen(!sidebarOpen)}
            className="text-slate-400 hover:text-white p-1 rounded"
            title="Toggle sidebar"
          >
            ☰
          </button>
          <div className="flex items-center gap-2">
            <div className="w-2 h-2 rounded-full bg-red-500 animate-pulse" />
            <span className="font-bold text-white tracking-wide text-sm">
              DISASTER RESPONSE SPATIAL AWARENESS
            </span>
          </div>
        </div>

        <div className="flex items-center gap-4">
          <ModeIndicator mode={mode} />
        </div>
      </header>

      {/* Alert banner for fallback / processing modes */}
      <AlertBanner />

      {/* Main content area */}
      <div className="flex flex-1 overflow-hidden">
        {/* Sidebar */}
        {sidebarOpen && (
          <div className="w-72 shrink-0 bg-navy-800 border-r border-navy-600 overflow-y-auto">
            <Sidebar />
          </div>
        )}

        {/* Main viewer */}
        <div className="flex-1 relative">
          {viewMode === '3d' ? <ThreeViewer /> : <FloorPlanView />}
        </div>
      </div>

      {/* Status bar */}
      <StatusBar />
    </div>
  )
}

function ModeIndicator({ mode }: { mode: string }) {
  const colors: Record<string, string> = {
    idle: 'bg-slate-600 text-slate-300',
    phase1_processing: 'bg-yellow-600 text-yellow-100 animate-pulse',
    phase1_complete: 'bg-blue-700 text-blue-100',
    phase2_active: 'bg-red-700 text-red-100',
    fallback_only: 'bg-orange-700 text-orange-100',
  }
  const labels: Record<string, string> = {
    idle: 'IDLE',
    phase1_processing: 'PROCESSING...',
    phase1_complete: 'BASELINE READY',
    phase2_active: '⚠ CRISIS MODE',
    fallback_only: '⚠ FALLBACK',
  }
  return (
    <span className={`px-2 py-1 rounded text-xs font-bold ${colors[mode] ?? 'bg-slate-600'}`}>
      {labels[mode] ?? mode.toUpperCase()}
    </span>
  )
}
