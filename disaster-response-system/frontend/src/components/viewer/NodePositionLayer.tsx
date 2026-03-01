import React from 'react'
import { Html, Billboard } from '@react-three/drei'
import type { NodeInfo } from '../../types/scene'

interface Props {
  nodes: NodeInfo[]
}

export function NodePositionLayer({ nodes }: Props) {
  const activeNodes = nodes.filter((n) => n.status !== 'offline' && (n.position_x !== 0 || n.position_y !== 0))

  return (
    <group>
      {activeNodes.map((node) => (
        <NodeMarker key={node.node_id} node={node} />
      ))}
    </group>
  )
}

function NodeMarker({ node }: { node: NodeInfo }) {
  const color = node.status === 'active' ? '#60a5fa' :
                node.status === 'calibrating' ? '#fbbf24' : '#94a3b8'

  return (
    <group position={[node.position_x, 0, node.position_y]}>
      {/* Base sphere */}
      <mesh position={[0, 0.2, 0]}>
        <sphereGeometry args={[0.15, 12, 12]} />
        <meshStandardMaterial color={color} emissive={color} emissiveIntensity={0.6} />
      </mesh>

      {/* Antenna line */}
      <mesh position={[0, 0.55, 0]}>
        <cylinderGeometry args={[0.015, 0.015, 0.7, 6]} />
        <meshStandardMaterial color={color} />
      </mesh>

      {/* Sensing radius ring */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.01, 0]}>
        <ringGeometry args={[3.5, 3.7, 64]} />
        <meshBasicMaterial color={color} transparent opacity={0.15} />
      </mesh>

      {/* Label */}
      <Billboard position={[0, 1.1, 0]}>
        <Html center>
          <div
            style={{
              background: 'rgba(10,15,26,0.85)',
              border: `1px solid ${color}`,
              borderRadius: '4px',
              padding: '2px 6px',
              fontSize: '9px',
              color,
              fontWeight: 'bold',
              whiteSpace: 'nowrap',
            }}
          >
            N{node.node_id} [{node.ip}]
          </div>
        </Html>
      </Billboard>
    </group>
  )
}
