import React, { useState } from 'react'
import { useSceneStore } from '../../store/sceneStore'
import { api } from '../../services/api'

export function TimelineSlider() {
  const timeline = useSceneStore((s) => s.timeline)
  const updateOverlays = useSceneStore((s) => s.updateOverlays)
  const [index, setIndex] = useState(timeline.length - 1)
  const [live, setLive] = useState(true)

  if (timeline.length < 2) return null

  const handleChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const idx = parseInt(e.target.value)
    setIndex(idx)
    const isLive = idx === timeline.length - 1
    setLive(isLive)

    if (!isLive) {
      try {
        const snap = await api.getTimelineSnapshot(idx)
        if (snap) {
          updateOverlays(snap.obstructions ?? [], snap.humans ?? [])
        }
      } catch {
        // ignore
      }
    }
  }

  const timestamp = timeline[index]?.timestamp
  const timeStr = timestamp
    ? new Date(timestamp * 1000).toLocaleTimeString()
    : '—'

  return (
    <div className="space-y-1">
      <div className="flex justify-between text-xs text-slate-400">
        <span>Past</span>
        <span className={live ? 'text-green-400 font-bold' : 'text-yellow-400'}>
          {live ? '● LIVE' : timeStr}
        </span>
        <span>Now</span>
      </div>
      <input
        type="range"
        min={0}
        max={timeline.length - 1}
        value={index}
        onChange={handleChange}
        className="w-full accent-blue-500"
      />
      {!live && (
        <button
          onClick={() => {
            setIndex(timeline.length - 1)
            setLive(true)
          }}
          className="w-full py-1 bg-green-800 hover:bg-green-700 text-green-200 text-xs rounded"
        >
          Return to Live
        </button>
      )}
    </div>
  )
}
