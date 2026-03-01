import React, { useRef, Suspense } from 'react'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { OrbitControls, PerspectiveCamera, Stars, Grid } from '@react-three/drei'
import * as THREE from 'three'
import { PointCloudLayer } from './PointCloudLayer'
import { ObstructionLayer } from './ObstructionLayer'
import { HumanMarkerLayer } from './HumanMarkerLayer'
import { NodePositionLayer } from './NodePositionLayer'
import { useSceneStore } from '../../store/sceneStore'
import { CoordinateAligner } from './CoordinateAligner'

// ─── View presets ────────────────────────────────────────────────────────────
type ViewPreset = 'isometric' | 'top' | 'front' | 'back' | 'left' | 'right'

const PRESETS: Record<ViewPreset, { pos: [number, number, number]; look: [number, number, number] }> = {
  isometric: { pos: [6, 6, 6],       look: [0, 0, 0] },
  top:       { pos: [0.001, 15, 0.001], look: [0, 0, 0] },
  front:     { pos: [0, 1.5, 12],    look: [0, 0, 0] },
  back:      { pos: [0, 1.5, -12],   look: [0, 0, 0] },
  left:      { pos: [-12, 1.5, 0],   look: [0, 0, 0] },
  right:     { pos: [12, 1.5, 0],    look: [0, 0, 0] },
}

const PRESET_LABELS: Record<ViewPreset, string> = {
  isometric: '⬡ ISO',
  top:   '⬆ Top',
  front: '↑ Front',
  back:  '↓ Back',
  left:  '← Left',
  right: '→ Right',
}

// Shared mutable animation state — lives outside React to avoid re-renders
const anim = {
  active: false,
  targetPos: new THREE.Vector3(6, 6, 6),
  targetLook: new THREE.Vector3(0, 0, 0),
}

function jumpToPreset(preset: ViewPreset) {
  const p = PRESETS[preset]
  anim.targetPos.set(...p.pos)
  anim.targetLook.set(...p.look)
  anim.active = true
}

// ─── Camera animator (runs inside Canvas) ────────────────────────────────────
function CameraAnimator({ controlsRef }: { controlsRef: React.RefObject<any> }) {
  const { camera } = useThree()

  useFrame(() => {
    if (!anim.active) return

    camera.position.lerp(anim.targetPos, 0.09)

    if (controlsRef.current) {
      controlsRef.current.target.lerp(anim.targetLook, 0.09)
      controlsRef.current.update()
    }

    if (camera.position.distanceTo(anim.targetPos) < 0.02) {
      camera.position.copy(anim.targetPos)
      if (controlsRef.current) {
        controlsRef.current.target.copy(anim.targetLook)
        controlsRef.current.update()
      }
      anim.active = false
    }
  })

  return null
}

// ─── Main viewer ─────────────────────────────────────────────────────────────
export function ThreeViewer() {
  const plyUrl      = useSceneStore((s) => s.plyUrl)
  const obstructions = useSceneStore((s) => s.obstructions)
  const humans      = useSceneStore((s) => s.humans)
  const nodes       = useSceneStore((s) => s.nodes)
  const controlsRef = useRef<any>(null)

  return (
    <div className="w-full h-full bg-navy-900 relative">
      <Canvas shadows>
        <color attach="background" args={['#0a0f1a']} />
        <ambientLight intensity={0.3} />
        <directionalLight position={[5, 10, 5]} intensity={0.8} />
        <pointLight position={[-5, 5, -5]} intensity={0.3} color="#4080ff" />

        <PerspectiveCamera makeDefault fov={60} position={[6, 6, 6]} near={0.01} far={1000} />

        <OrbitControls
          ref={controlsRef}
          enablePan
          enableZoom
          enableRotate
          panSpeed={0.8}
          zoomSpeed={0.8}
          rotateSpeed={0.6}
          /* No maxPolarAngle restriction — allows viewing from below too */
        />

        {/* Smooth camera animation driven by preset buttons */}
        <CameraAnimator controlsRef={controlsRef} />

        {/* Background stars */}
        <Stars radius={100} depth={50} count={2000} factor={2} saturation={0} />

        {/* Grid floor reference */}
        <Grid
          args={[20, 20]}
          cellColor="#1e293b"
          sectionColor="#2d3748"
          fadeDistance={30}
          position={[0, -0.01, 0]}
        />

        <Suspense fallback={null}>
          {plyUrl && <PointCloudLayer plyUrl={plyUrl} />}
          <ObstructionLayer obstructions={obstructions} />
          <HumanMarkerLayer humans={humans} />
          <NodePositionLayer nodes={Object.values(nodes)} />
          <CoordinateAligner />
        </Suspense>
      </Canvas>

      {/* ── View preset toolbar ── */}
      <div className="absolute top-3 left-1/2 -translate-x-1/2 flex gap-1 bg-navy-900/80 backdrop-blur border border-navy-600 rounded-lg p-1">
        {(Object.keys(PRESETS) as ViewPreset[]).map((preset) => (
          <button
            key={preset}
            onClick={() => jumpToPreset(preset)}
            className="px-2.5 py-1 text-xs text-slate-300 hover:text-white hover:bg-navy-600 rounded transition-colors whitespace-nowrap"
            title={`Snap camera to ${preset} view`}
          >
            {PRESET_LABELS[preset]}
          </button>
        ))}
      </div>

      {/* ── Navigation hint ── */}
      <div className="absolute top-3 right-3 bg-navy-900/70 backdrop-blur border border-navy-700 rounded px-2 py-1 text-xs text-slate-500 space-y-0.5">
        <div>Drag — rotate</div>
        <div>Scroll — zoom</div>
        <div>Right-drag — pan</div>
      </div>

      {/* ── Legend ── */}
      <div className="absolute bottom-4 right-4 bg-navy-800/80 backdrop-blur rounded border border-navy-600 p-2 text-xs space-y-1">
        <div className="text-slate-400 font-bold mb-1">Legend</div>
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 bg-red-500/70 rounded" />
          <span className="text-slate-300">Obstruction</span>
        </div>
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 bg-orange-500 rounded-full" />
          <span className="text-slate-300">Human Detected</span>
        </div>
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 bg-blue-400 rounded-full" />
          <span className="text-slate-300">ESP32 Node</span>
        </div>
      </div>

      {/* ── Empty state hint ── */}
      {!plyUrl && (
        <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
          <div className="text-center text-slate-600">
            <div className="text-4xl mb-2">🏚</div>
            <p className="text-sm">Upload video and click Build 3D to load scene</p>
            <p className="text-xs mt-1">or connect ESP32 nodes for fallback mode</p>
          </div>
        </div>
      )}
    </div>
  )
}
