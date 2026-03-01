import React from 'react'
import { VideoUpload } from '../controls/VideoUpload'
import { Esp32Panel } from '../controls/Esp32Panel'
import { ViewToggle } from '../controls/ViewToggle'
import { TimelineSlider } from '../controls/TimelineSlider'
import { useSceneStore } from '../../store/sceneStore'

export function Sidebar() {
  const mode = useSceneStore((s) => s.mode)
  const plyUrl = useSceneStore((s) => s.plyUrl)
  const phase1Progress = useSceneStore((s) => s.phase1Progress)
  const phase1Message = useSceneStore((s) => s.phase1Message)
  const timeline = useSceneStore((s) => s.timeline)

  const isProcessing = mode === 'phase1_processing'

  return (
    <div className="flex flex-col h-full p-3 gap-4">
      {/* Video Section */}
      <section>
        <SectionLabel label="Video Input" />
        <VideoUpload />
      </section>

      {/* Phase 1 Progress */}
      {isProcessing && (
        <section>
          <SectionLabel label="Processing" />
          <Phase1Progress progress={phase1Progress} message={phase1Message} />
        </section>
      )}

      {/* View Toggle */}
      {plyUrl && (
        <section>
          <SectionLabel label="View" />
          <ViewToggle />
        </section>
      )}

      {/* ESP32 Section */}
      <section>
        <SectionLabel label="ESP32 Nodes" />
        <Esp32Panel />
      </section>

      {/* Timeline */}
      {timeline.length > 1 && (
        <section>
          <SectionLabel label="Timeline" />
          <TimelineSlider />
        </section>
      )}
    </div>
  )
}

function SectionLabel({ label }: { label: string }) {
  return (
    <div className="text-xs font-bold text-slate-500 uppercase tracking-widest mb-2">
      {label}
    </div>
  )
}

function Phase1Progress({
  progress,
  message,
}: {
  progress: Record<string, number>
  message: string
}) {
  const stages = [
    { key: 'extracting_frames', label: 'Extracting Frames' },
    { key: 'colmap_sfm', label: 'Structure-from-Motion' },
    { key: 'depth_estimation', label: 'Depth Estimation' },
    { key: 'semantic_segmentation', label: 'Semantic Segmentation' },
    { key: 'reconstruction_3d', label: '3D Reconstruction' },
    { key: 'reconstruction_2d', label: '2D Floor Plan' },
  ]

  return (
    <div className="space-y-2">
      {stages.map(({ key, label }) => {
        const pct = progress[key] ?? -1
        if (pct < 0) return null
        return (
          <div key={key}>
            <div className="flex justify-between text-xs text-slate-400 mb-1">
              <span>{label}</span>
              <span>{Math.round(pct * 100)}%</span>
            </div>
            <div className="h-1.5 bg-navy-700 rounded-full overflow-hidden">
              <div
                className="h-full bg-blue-500 rounded-full transition-all duration-300"
                style={{ width: `${pct * 100}%` }}
              />
            </div>
          </div>
        )
      })}
      {message && (
        <p className="text-xs text-slate-400 italic mt-1">{message}</p>
      )}
    </div>
  )
}
