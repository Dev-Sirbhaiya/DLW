import React, { useState } from 'react'
import { ThreeEvent } from '@react-three/fiber'
import type { ObstructionZone } from '../../types/scene'

interface Props {
  obstructions: ObstructionZone[]
}

export function ObstructionLayer({ obstructions }: Props) {
  const [selected, setSelected] = useState<string | null>(null)

  return (
    <group>
      {obstructions.map((zone) => (
        <ObstructionBox
          key={zone.zone_id}
          zone={zone}
          selected={selected === zone.zone_id}
          onClick={() => setSelected(selected === zone.zone_id ? null : zone.zone_id)}
        />
      ))}
    </group>
  )
}

function ObstructionBox({
  zone,
  selected,
  onClick,
}: {
  zone: ObstructionZone
  selected: boolean
  onClick: () => void
}) {
  // Position: center of the box in world space
  // x_m, y_m are room coords, height fixed at 1.5m
  const cx = zone.x_m + zone.width_m / 2
  const cy = 0.75  // half height
  const cz = zone.y_m + zone.height_m / 2

  const opacity = zone.confirmed ? 0.55 : 0.3
  const color = zone.confirmed ? '#ef4444' : '#f97316'

  return (
    <group>
      <mesh
        position={[cx, cy, cz]}
        onClick={(e: ThreeEvent<MouseEvent>) => { e.stopPropagation(); onClick() }}
      >
        <boxGeometry args={[zone.width_m, 1.5, zone.height_m]} />
        <meshStandardMaterial
          color={color}
          transparent
          opacity={opacity}
          roughness={0.8}
        />
      </mesh>

      {/* Wireframe outline */}
      <mesh position={[cx, cy, cz]}>
        <boxGeometry args={[zone.width_m, 1.5, zone.height_m]} />
        <meshBasicMaterial color={color} wireframe opacity={0.8} transparent />
      </mesh>

      {/* Tooltip on selection */}
      {selected && (
        <Html position={[cx, 1.8, cz]}>
          <div className="bg-navy-800 border border-red-700 rounded p-2 text-xs text-white whitespace-nowrap">
            <div className="font-bold text-red-400">Obstruction</div>
            <div>Conf: {Math.round(zone.confidence * 100)}%</div>
            <div>Size: {zone.width_m.toFixed(1)}×{zone.height_m.toFixed(1)}m</div>
          </div>
        </Html>
      )}
    </group>
  )
}

// Inline Html helper (Three.js R3F html overlay)
import { Html } from '@react-three/drei'
