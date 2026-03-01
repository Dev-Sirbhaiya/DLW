import React, { useEffect, useRef, useState } from 'react'
import { useLoader, useThree } from '@react-three/fiber'
import { PLYLoader } from 'three/examples/jsm/loaders/PLYLoader.js'
import * as THREE from 'three'

interface Props {
  plyUrl: string
}

export function PointCloudLayer({ plyUrl }: Props) {
  const geometry = useLoader(PLYLoader, plyUrl)
  const { camera } = useThree()
  const pointsRef = useRef<THREE.Points>(null)

  useEffect(() => {
    if (!geometry) return
    geometry.computeBoundingBox()
    const box = geometry.boundingBox!
    const center = new THREE.Vector3()
    box.getCenter(center)
    const size = new THREE.Vector3()
    box.getSize(size)

    // Auto-center the point cloud
    geometry.translate(-center.x, -center.y, -center.z)

    // Fit camera to bounding box
    const maxDim = Math.max(size.x, size.y, size.z)
    camera.position.set(maxDim, maxDim * 0.8, maxDim)
    camera.lookAt(0, 0, 0)
  }, [geometry, camera])

  if (!geometry) return null

  // Add color attribute if missing (default white)
  if (!geometry.attributes.color) {
    const count = geometry.attributes.position.count
    const colors = new Float32Array(count * 3).fill(0.8)
    geometry.setAttribute('color', new THREE.BufferAttribute(colors, 3))
  }

  return (
    <points ref={pointsRef}>
      <primitive object={geometry} attach="geometry" />
      <pointsMaterial
        size={0.02}
        vertexColors
        sizeAttenuation
        transparent
        opacity={0.85}
      />
    </points>
  )
}
