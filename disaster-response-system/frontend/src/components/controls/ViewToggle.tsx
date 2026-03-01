import React from 'react'
import { useSceneStore } from '../../store/sceneStore'

export function ViewToggle() {
  const viewMode = useSceneStore((s) => s.viewMode)
  const setViewMode = useSceneStore((s) => s.setViewMode)

  return (
    <div className="flex rounded overflow-hidden border border-navy-600">
      <button
        onClick={() => setViewMode('3d')}
        className={`flex-1 py-1.5 text-xs font-bold transition-colors ${
          viewMode === '3d'
            ? 'bg-blue-700 text-white'
            : 'bg-navy-700 text-slate-400 hover:bg-navy-600'
        }`}
      >
        3D View
      </button>
      <button
        onClick={() => setViewMode('2d')}
        className={`flex-1 py-1.5 text-xs font-bold transition-colors ${
          viewMode === '2d'
            ? 'bg-blue-700 text-white'
            : 'bg-navy-700 text-slate-400 hover:bg-navy-600'
        }`}
      >
        2D Floor Plan
      </button>
    </div>
  )
}
