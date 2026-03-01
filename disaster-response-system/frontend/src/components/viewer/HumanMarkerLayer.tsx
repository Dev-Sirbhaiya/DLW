import React, { useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import { Html, Billboard } from '@react-three/drei'
import * as THREE from 'three'
import type { HumanMarker } from '../../types/scene'

interface Props {
  humans: HumanMarker[]
}

export function HumanMarkerLayer({ humans }: Props) {
  return (
    <group>
      {humans.map((human) => (
        <HumanMarkerMesh key={human.marker_id} human={human} />
      ))}
    </group>
  )
}

function HumanMarkerMesh({ human }: { human: HumanMarker }) {
  const ringRef = useRef<THREE.Mesh>(null)

  // Pulse animation
  useFrame(({ clock }) => {
    if (ringRef.current) {
      const t = clock.getElapsedTime()
      const scale = 1 + 0.3 * Math.sin(t * 3)
      ringRef.current.scale.setScalar(scale)
    }
  })

  const activityColor = {
    breathing: '#22c55e',
    moving: '#f97316',
    stationary: '#eab308',
    none: '#94a3b8',
  }[human.activity] ?? '#94a3b8'

  return (
    <group position={[human.x_m, 0, human.y_m]}>
      {/* Pulsing ring on floor */}
      <mesh ref={ringRef} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.01, 0]}>
        <ringGeometry args={[0.3, 0.45, 32]} />
        <meshBasicMaterial color={activityColor} transparent opacity={0.6} side={THREE.DoubleSide} />
      </mesh>

      {/* Vertical pole */}
      <mesh position={[0, 0.9, 0]}>
        <cylinderGeometry args={[0.04, 0.04, 1.8, 8]} />
        <meshStandardMaterial color={activityColor} emissive={activityColor} emissiveIntensity={0.4} />
      </mesh>

      {/* Head sphere */}
      <mesh position={[0, 1.9, 0]}>
        <sphereGeometry args={[0.18, 16, 16]} />
        <meshStandardMaterial color={activityColor} emissive={activityColor} emissiveIntensity={0.5} />
      </mesh>

      {/* Billboard label */}
      <Billboard position={[0, 2.4, 0]}>
        <Html center>
          <div
            style={{
              background: 'rgba(10,15,26,0.85)',
              border: `1px solid ${activityColor}`,
              borderRadius: '4px',
              padding: '2px 6px',
              fontSize: '10px',
              color: activityColor,
              fontWeight: 'bold',
              whiteSpace: 'nowrap',
            }}
          >
            {human.activity.toUpperCase()} {Math.round(human.probability * 100)}%
          </div>
        </Html>
      </Billboard>
    </group>
  )
}
