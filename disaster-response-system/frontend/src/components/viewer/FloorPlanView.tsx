import React, { useRef, useEffect, useState, useCallback } from 'react'
import { useSceneStore } from '../../store/sceneStore'
import type { FloorplanData, ObstructionZone, HumanMarker } from '../../types/scene'

const CELL_COLORS = {
  0: '#1a2035',      // free space — dark navy
  1: '#1e3a4a',      // wall/occupied — slightly lighter
  2: '#1a3a2a',      // passable zone — tinted green
}

export function FloorPlanView() {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const containerRef = useRef<HTMLDivElement>(null)
  const floorplanData = useSceneStore((s) => s.floorplanData)
  const obstructions = useSceneStore((s) => s.obstructions)
  const humans = useSceneStore((s) => s.humans)
  const nodes = useSceneStore((s) => s.nodes)
  const mode = useSceneStore((s) => s.mode)
  const [scale, setScale] = useState(1)
  const [offset, setOffset] = useState({ x: 0, y: 0 })
  const [hoveredZone, setHoveredZone] = useState<string | null>(null)

  // Redraw canvas whenever data changes
  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    const W = canvas.width
    const H = canvas.height

    ctx.clearRect(0, 0, W, H)
    ctx.fillStyle = '#0a0f1a'
    ctx.fillRect(0, 0, W, H)

    if (!floorplanData) {
      drawNoDataState(ctx, W, H, mode)
      return
    }

    drawFloorplan(ctx, floorplanData, W, H, scale, offset)
    drawObstructions(ctx, obstructions, floorplanData, W, H, scale, offset, hoveredZone)
    drawHumans(ctx, humans, floorplanData, W, H, scale, offset)
    drawNodes(ctx, Object.values(nodes), floorplanData, W, H, scale, offset)
    drawLegend(ctx, W, H)
    drawScale(ctx, floorplanData, W, H, scale)

  }, [floorplanData, obstructions, humans, nodes, mode, scale, offset, hoveredZone])

  // Auto-fit on data load
  useEffect(() => {
    if (floorplanData && canvasRef.current) {
      const W = canvasRef.current.width
      const H = canvasRef.current.height
      const gridW = floorplanData.grid_w
      const gridH = floorplanData.grid_h
      const autoScale = Math.min(
        (W - 60) / gridW,
        (H - 60) / gridH
      )
      setScale(autoScale)
      setOffset({ x: 30, y: 30 })
    }
  }, [floorplanData])

  // Canvas resize
  useEffect(() => {
    const updateSize = () => {
      const canvas = canvasRef.current
      const container = containerRef.current
      if (!canvas || !container) return
      canvas.width = container.clientWidth
      canvas.height = container.clientHeight
    }
    updateSize()
    const observer = new ResizeObserver(updateSize)
    if (containerRef.current) observer.observe(containerRef.current)
    return () => observer.disconnect()
  }, [])

  // Zoom with wheel
  const handleWheel = useCallback((e: React.WheelEvent) => {
    e.preventDefault()
    const factor = e.deltaY > 0 ? 0.9 : 1.1
    setScale((s) => Math.max(0.5, Math.min(50, s * factor)))
  }, [])

  // Pan with drag
  const dragging = useRef(false)
  const dragStart = useRef({ x: 0, y: 0 })

  return (
    <div ref={containerRef} className="w-full h-full relative bg-navy-900" onWheel={handleWheel}>
      <canvas
        ref={canvasRef}
        className="w-full h-full"
        onMouseDown={(e) => {
          dragging.current = true
          dragStart.current = { x: e.clientX - offset.x, y: e.clientY - offset.y }
        }}
        onMouseMove={(e) => {
          if (dragging.current) {
            setOffset({
              x: e.clientX - dragStart.current.x,
              y: e.clientY - dragStart.current.y,
            })
          }
        }}
        onMouseUp={() => { dragging.current = false }}
        onMouseLeave={() => { dragging.current = false }}
      />

      {/* Controls hint */}
      <div className="absolute bottom-4 left-4 text-xs text-slate-600">
        Scroll to zoom · Drag to pan
      </div>

      {/* Zoom controls */}
      <div className="absolute top-4 right-4 flex flex-col gap-1">
        <button
          onClick={() => setScale((s) => Math.min(50, s * 1.2))}
          className="w-8 h-8 bg-navy-700 hover:bg-navy-600 text-white rounded text-sm flex items-center justify-center"
        >+</button>
        <button
          onClick={() => setScale((s) => Math.max(0.5, s * 0.8))}
          className="w-8 h-8 bg-navy-700 hover:bg-navy-600 text-white rounded text-sm flex items-center justify-center"
        >−</button>
      </div>
    </div>
  )
}

function drawFloorplan(
  ctx: CanvasRenderingContext2D,
  fp: FloorplanData,
  W: number, H: number,
  scale: number, offset: { x: number; y: number }
) {
  const { grid, grid_w, grid_h } = fp
  const cs = scale  // cell size in pixels

  for (let gy = 0; gy < grid_h; gy++) {
    for (let gx = 0; gx < grid_w; gx++) {
      const val = grid[gy][gx]
      const px = offset.x + gx * cs
      const py = offset.y + gy * cs

      if (val === 0) {
        ctx.fillStyle = '#111827'
      } else if (val === 1) {
        ctx.fillStyle = '#374151'
      } else if (val === 2) {
        ctx.fillStyle = '#065f46'  // passable zone (door/window)
      }

      ctx.fillRect(px, py, cs, cs)

      // Grid lines at low zoom
      if (cs > 6) {
        ctx.strokeStyle = '#0f172a'
        ctx.lineWidth = 0.5
        ctx.strokeRect(px, py, cs, cs)
      }
    }
  }
}

function drawObstructions(
  ctx: CanvasRenderingContext2D,
  obstructions: ObstructionZone[],
  fp: FloorplanData,
  W: number, H: number,
  scale: number, offset: { x: number; y: number },
  hovered: string | null
) {
  for (const zone of obstructions) {
    if (!zone.confirmed) continue

    const gx = (zone.x_m - fp.origin_x_m) / fp.resolution_m
    const gy = (zone.y_m - fp.origin_y_m) / fp.resolution_m
    const gw = zone.width_m / fp.resolution_m
    const gh = zone.height_m / fp.resolution_m

    const px = offset.x + gx * scale
    const py = offset.y + gy * scale
    const pw = gw * scale
    const ph = gh * scale

    // Fill
    ctx.fillStyle = hovered === zone.zone_id
      ? 'rgba(239,68,68,0.7)'
      : 'rgba(239,68,68,0.45)'
    ctx.fillRect(px, py, pw, ph)

    // Border
    ctx.strokeStyle = '#ef4444'
    ctx.lineWidth = 2
    ctx.strokeRect(px, py, pw, ph)

    // Confidence label
    if (scale > 8) {
      ctx.fillStyle = '#fca5a5'
      ctx.font = `${Math.max(9, scale * 0.8)}px monospace`
      ctx.fillText(`${Math.round(zone.confidence * 100)}%`, px + 2, py + 12)
    }
  }
}

function drawHumans(
  ctx: CanvasRenderingContext2D,
  humans: HumanMarker[],
  fp: FloorplanData,
  W: number, H: number,
  scale: number, offset: { x: number; y: number }
) {
  for (const human of humans) {
    const gx = (human.x_m - fp.origin_x_m) / fp.resolution_m
    const gy = (human.y_m - fp.origin_y_m) / fp.resolution_m
    const px = offset.x + gx * scale
    const py = offset.y + gy * scale
    const r = Math.max(6, scale * 0.8)

    // Pulsing circle
    const alpha = 0.5 + 0.3 * Math.sin(Date.now() / 500)
    ctx.beginPath()
    ctx.arc(px, py, r * 1.6, 0, Math.PI * 2)
    ctx.fillStyle = `rgba(249,115,22,${alpha * 0.3})`
    ctx.fill()

    ctx.beginPath()
    ctx.arc(px, py, r, 0, Math.PI * 2)
    ctx.fillStyle = '#f97316'
    ctx.fill()

    // Person icon text
    ctx.fillStyle = '#fff'
    ctx.font = `${r * 1.2}px sans-serif`
    ctx.textAlign = 'center'
    ctx.textBaseline = 'middle'
    ctx.fillText('👤', px, py)
    ctx.textAlign = 'left'

    // Label
    if (scale > 5) {
      ctx.fillStyle = '#fdba74'
      ctx.font = '10px monospace'
      ctx.fillText(
        `${human.activity} ${Math.round(human.probability * 100)}%`,
        px + r + 2,
        py + 4
      )
    }
  }
}

function drawNodes(
  ctx: CanvasRenderingContext2D,
  nodes: any[],
  fp: FloorplanData,
  W: number, H: number,
  scale: number, offset: { x: number; y: number }
) {
  for (const node of nodes) {
    if (node.status === 'offline') continue
    if (node.position_x === 0 && node.position_y === 0) continue

    const gx = (node.position_x - fp.origin_x_m) / fp.resolution_m
    const gy = (node.position_y - fp.origin_y_m) / fp.resolution_m
    const px = offset.x + gx * scale
    const py = offset.y + gy * scale

    // Sensing radius
    const senseR = 3.5 / fp.resolution_m * scale
    ctx.beginPath()
    ctx.arc(px, py, senseR, 0, Math.PI * 2)
    ctx.strokeStyle = 'rgba(96,165,250,0.2)'
    ctx.lineWidth = 1.5
    ctx.stroke()

    // Node marker
    ctx.beginPath()
    ctx.arc(px, py, 6, 0, Math.PI * 2)
    ctx.fillStyle = '#3b82f6'
    ctx.fill()
    ctx.strokeStyle = '#93c5fd'
    ctx.lineWidth = 2
    ctx.stroke()

    // Label
    ctx.fillStyle = '#93c5fd'
    ctx.font = '10px monospace'
    ctx.fillText(`N${node.node_id}`, px + 8, py + 4)
  }
}

function drawLegend(ctx: CanvasRenderingContext2D, W: number, H: number) {
  const items = [
    { color: '#374151', label: 'Wall' },
    { color: '#065f46', label: 'Door/Window' },
    { color: 'rgba(239,68,68,0.6)', label: 'Obstruction' },
    { color: '#f97316', label: 'Human' },
    { color: '#3b82f6', label: 'ESP32 Node' },
  ]

  const x = W - 120
  let y = 10
  ctx.fillStyle = 'rgba(10,15,26,0.75)'
  ctx.fillRect(x - 5, y - 5, 115, items.length * 18 + 10)

  for (const item of items) {
    ctx.fillStyle = item.color
    ctx.fillRect(x, y, 12, 12)
    ctx.fillStyle = '#cbd5e1'
    ctx.font = '10px sans-serif'
    ctx.fillText(item.label, x + 16, y + 10)
    y += 18
  }
}

function drawScale(ctx: CanvasRenderingContext2D, fp: FloorplanData, W: number, H: number, scale: number) {
  // 1-meter scale bar
  const barPx = scale / fp.resolution_m
  const bx = 10
  const by = H - 20
  ctx.strokeStyle = '#94a3b8'
  ctx.lineWidth = 2
  ctx.beginPath()
  ctx.moveTo(bx, by)
  ctx.lineTo(bx + barPx, by)
  ctx.moveTo(bx, by - 4)
  ctx.lineTo(bx, by + 4)
  ctx.moveTo(bx + barPx, by - 4)
  ctx.lineTo(bx + barPx, by + 4)
  ctx.stroke()
  ctx.fillStyle = '#94a3b8'
  ctx.font = '10px monospace'
  ctx.fillText('1 m', bx + barPx / 2 - 8, by - 6)
}

function drawNoDataState(ctx: CanvasRenderingContext2D, W: number, H: number, mode: string) {
  ctx.fillStyle = '#1e293b'
  ctx.font = '14px sans-serif'
  ctx.textAlign = 'center'
  ctx.fillText(
    mode === 'fallback_only'
      ? 'ESP32 fallback mode — calibrate nodes to see spatial map'
      : 'Upload video and click Build 3D + 2D to generate floor plan',
    W / 2, H / 2
  )
  ctx.textAlign = 'left'
}
