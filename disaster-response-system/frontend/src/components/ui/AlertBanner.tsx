import React from 'react'
import { useSceneStore } from '../../store/sceneStore'

export function AlertBanner() {
  const mode = useSceneStore((s) => s.mode)

  if (mode === 'fallback_only') {
    return (
      <div className="bg-orange-900/80 border-b border-orange-700 px-4 py-2 text-xs text-orange-200 flex items-center gap-2 shrink-0">
        <span className="text-orange-400 text-base">⚠</span>
        <div>
          <span className="font-bold">FALLBACK MODE</span>
          {' — '}No video baseline available. Spatial accuracy is meter-level only.
          3D reconstruction not available. Connect a camera and run Phase 1 for full accuracy.
        </div>
      </div>
    )
  }

  if (mode === 'phase2_active') {
    return (
      <div className="bg-red-900/60 border-b border-red-700 px-4 py-1.5 text-xs text-red-200 flex items-center gap-2 shrink-0">
        <span className="text-red-400 text-base animate-pulse">🚨</span>
        <span className="font-bold">CRISIS MODE ACTIVE</span>
        {' — '}ESP32 sensors detecting changes in real-time. Model updating continuously.
      </div>
    )
  }

  return null
}
