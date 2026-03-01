import React, { useCallback, useState, useRef, useEffect } from 'react'
import { useFileUpload } from '../../hooks/useFileUpload'
import { api } from '../../services/api'
import type {
  ModelInfo, BuildMode, Reconstruction3DModel, Reconstruction2DModel, QualityPreset,
} from '../../types/api'

const QUALITY_OPTIONS: { value: QualityPreset; label: string; desc: string }[] = [
  { value: 'fast', label: 'Fast', desc: '~2 min' },
  { value: 'medium', label: 'Medium', desc: '~5 min' },
  { value: 'high', label: 'High', desc: '~15 min' },
  { value: 'ultra', label: 'Ultra', desc: '30+ min' },
]

const BUILD_MODES: { value: BuildMode; label: string }[] = [
  { value: 'both', label: '3D + 2D' },
  { value: '3d_only', label: '3D Only' },
  { value: '2d_only', label: '2D Only' },
]

export function VideoUpload() {
  const { upload, uploading, uploadPct, sessionId, error } = useFileUpload()
  const [building, setBuilding] = useState(false)
  const [buildMessage, setBuildMessage] = useState('')
  const [dragOver, setDragOver] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)

  // Model selection state
  const [buildMode, setBuildMode] = useState<BuildMode>('both')
  const [model3d, setModel3d] = useState<Reconstruction3DModel>('nerfstudio_splatfacto')
  const [model2d, setModel2d] = useState<Reconstruction2DModel>('nerfstudio_projection')
  const [quality, setQuality] = useState<QualityPreset>('high')

  // Available models from backend
  const [models3d, setModels3d] = useState<ModelInfo[]>([])
  const [models2d, setModels2d] = useState<ModelInfo[]>([])
  const [hasGpu, setHasGpu] = useState(false)
  const [showAdvanced, setShowAdvanced] = useState(false)

  // Fetch available models on mount
  useEffect(() => {
    api.getAvailableModels().then((res) => {
      setModels3d(res.models_3d)
      setModels2d(res.models_2d)
      setHasGpu(res.has_gpu)
      // Default to best available model
      if (res.models_3d.length > 0) setModel3d(res.models_3d[0].id as Reconstruction3DModel)
      if (res.models_2d.length > 0) setModel2d(res.models_2d[0].id as Reconstruction2DModel)
    }).catch(() => {
      // Fallback: pointcloud + open3d always available
      setModels3d([{ id: 'pointcloud', name: 'Point Cloud', description: 'COLMAP + Depth', requires_gpu: false, requires_colmap: false, rank: 3 }])
      setModels2d([{ id: 'open3d_ransac', name: 'Open3D + RANSAC', description: 'Depth → RANSAC → grid', requires_gpu: false, requires_colmap: false, rank: 3 }])
    })
  }, [])

  const handleFile = useCallback(async (file: File) => {
    const sid = await upload(file)
    if (!sid) return
    setBuildMessage('Video uploaded. Configure options and click Build.')
  }, [upload])

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    setDragOver(false)
    const file = e.dataTransfer.files[0]
    if (file) handleFile(file)
  }, [handleFile])

  const handleBuild = async () => {
    if (!sessionId) return
    setBuilding(true)
    const modeLabel = BUILD_MODES.find((m) => m.value === buildMode)?.label ?? buildMode
    setBuildMessage(`Starting ${modeLabel} reconstruction...`)
    try {
      await api.buildWithConfig(sessionId, {
        build_mode: buildMode,
        model_3d: model3d,
        model_2d: model2d,
        quality,
      })
      setBuildMessage('Building — watch progress above...')
    } catch {
      setBuildMessage('Failed to start build')
    } finally {
      setBuilding(false)
    }
  }

  const handleWebcam = async () => {
    setBuilding(true)
    setBuildMessage('Capturing webcam (30s)...')
    try {
      const res = await api.captureWebcam(0, 30)
      setBuildMessage(`Webcam session: ${res.session_id}`)
    } catch {
      setBuildMessage('Webcam capture failed')
    } finally {
      setBuilding(false)
    }
  }

  const show3dSelect = buildMode !== '2d_only'
  const show2dSelect = buildMode !== '3d_only'

  return (
    <div className="space-y-2">
      {/* Drop zone */}
      <div
        onDrop={handleDrop}
        onDragOver={(e) => { e.preventDefault(); setDragOver(true) }}
        onDragLeave={() => setDragOver(false)}
        onClick={() => fileInputRef.current?.click()}
        className={`border-2 border-dashed rounded-lg p-4 text-center cursor-pointer transition-colors ${
          dragOver
            ? 'border-blue-500 bg-blue-900/20'
            : 'border-navy-500 hover:border-blue-600 bg-navy-700/30'
        }`}
      >
        <div className="text-2xl mb-1">🎬</div>
        <p className="text-xs text-slate-400">
          Drop video here or click to browse
        </p>
        <p className="text-xs text-slate-600 mt-0.5">MP4, MOV, AVI, WebM</p>
        <input
          ref={fileInputRef}
          type="file"
          accept="video/*"
          className="hidden"
          onChange={(e) => e.target.files?.[0] && handleFile(e.target.files[0])}
        />
      </div>

      {/* Upload progress */}
      {uploading && (
        <div>
          <div className="h-1.5 bg-navy-700 rounded-full overflow-hidden">
            <div
              className="h-full bg-blue-500 rounded-full transition-all"
              style={{ width: `${uploadPct}%` }}
            />
          </div>
          <p className="text-xs text-slate-400 text-center mt-1">Uploading {uploadPct}%</p>
        </div>
      )}

      {error && <p className="text-xs text-red-400">{error}</p>}

      {/* Build configuration & buttons */}
      {sessionId && !uploading && (
        <div className="space-y-2">
          <p className="text-xs text-green-400">✓ Session: {sessionId}</p>

          {/* Build Mode Selector */}
          <div>
            <label className="text-xs text-slate-400 block mb-1">Build Mode</label>
            <div className="grid grid-cols-3 gap-1">
              {BUILD_MODES.map(({ value, label }) => (
                <button
                  key={value}
                  onClick={() => setBuildMode(value)}
                  className={`py-1 text-xs rounded font-medium transition-colors ${
                    buildMode === value
                      ? 'bg-blue-600 text-white'
                      : 'bg-navy-700 text-slate-400 hover:bg-navy-600'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          {/* Advanced Settings Toggle */}
          <button
            onClick={() => setShowAdvanced(!showAdvanced)}
            className="w-full text-xs text-slate-500 hover:text-slate-300 flex items-center justify-center gap-1 transition-colors"
          >
            <span>{showAdvanced ? '▾' : '▸'}</span>
            <span>Model Selection & Quality</span>
          </button>

          {showAdvanced && (
            <div className="space-y-2 bg-navy-800/50 rounded-lg p-2">
              {/* 3D Model Select */}
              {show3dSelect && models3d.length > 0 && (
                <div>
                  <label className="text-xs text-slate-400 block mb-1">3D Model</label>
                  <select
                    value={model3d}
                    onChange={(e) => setModel3d(e.target.value as Reconstruction3DModel)}
                    className="w-full bg-navy-700 text-slate-200 text-xs rounded px-2 py-1.5 border border-navy-500 focus:border-blue-500 focus:outline-none"
                  >
                    {models3d.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.name} {m.requires_gpu && !hasGpu ? '(needs GPU)' : ''}
                      </option>
                    ))}
                  </select>
                  {models3d.find((m) => m.id === model3d)?.description && (
                    <p className="text-xs text-slate-600 mt-0.5">
                      {models3d.find((m) => m.id === model3d)?.description}
                    </p>
                  )}
                </div>
              )}

              {/* 2D Model Select */}
              {show2dSelect && models2d.length > 0 && (
                <div>
                  <label className="text-xs text-slate-400 block mb-1">2D Model</label>
                  <select
                    value={model2d}
                    onChange={(e) => setModel2d(e.target.value as Reconstruction2DModel)}
                    className="w-full bg-navy-700 text-slate-200 text-xs rounded px-2 py-1.5 border border-navy-500 focus:border-blue-500 focus:outline-none"
                  >
                    {models2d.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.name} {m.requires_gpu && !hasGpu ? '(needs GPU)' : ''}
                      </option>
                    ))}
                  </select>
                  {models2d.find((m) => m.id === model2d)?.description && (
                    <p className="text-xs text-slate-600 mt-0.5">
                      {models2d.find((m) => m.id === model2d)?.description}
                    </p>
                  )}
                </div>
              )}

              {/* Quality Preset */}
              <div>
                <label className="text-xs text-slate-400 block mb-1">Quality</label>
                <div className="grid grid-cols-4 gap-1">
                  {QUALITY_OPTIONS.map(({ value, label, desc }) => (
                    <button
                      key={value}
                      onClick={() => setQuality(value)}
                      className={`py-1 text-xs rounded transition-colors ${
                        quality === value
                          ? 'bg-blue-600 text-white'
                          : 'bg-navy-700 text-slate-400 hover:bg-navy-600'
                      }`}
                      title={desc}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>

              {/* GPU indicator */}
              <p className="text-xs text-slate-600">
                {hasGpu ? '🟢 GPU available' : '🟡 CPU only — some models unavailable'}
              </p>
            </div>
          )}

          {/* Build Button */}
          <button
            onClick={handleBuild}
            disabled={building}
            className="w-full py-2 bg-blue-700 hover:bg-blue-600 disabled:bg-blue-900 disabled:text-blue-700 text-white text-xs font-bold rounded transition-colors"
          >
            ▶ Build {BUILD_MODES.find((m) => m.value === buildMode)?.label ?? 'Reconstruction'}
          </button>
        </div>
      )}

      {/* Webcam button */}
      {!sessionId && (
        <button
          onClick={handleWebcam}
          disabled={uploading || building}
          className="w-full py-2 bg-navy-700 hover:bg-navy-600 text-slate-300 text-xs rounded border border-navy-500 transition-colors"
        >
          📷 Capture Webcam (30s)
        </button>
      )}

      {buildMessage && (
        <p className="text-xs text-slate-400 italic">{buildMessage}</p>
      )}
    </div>
  )
}
