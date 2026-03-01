export type SystemMode =
  | 'idle'
  | 'phase1_processing'
  | 'phase1_complete'
  | 'phase2_active'
  | 'fallback_only'

export interface NodeInfo {
  node_id: number
  ip: string
  status: 'connected' | 'calibrating' | 'active' | 'offline'
  last_seen: number
  position_x: number
  position_y: number
  baseline_quality: string
}

export interface ObstructionZone {
  zone_id: string
  x_m: number
  y_m: number
  width_m: number
  height_m: number
  confidence: number
  confirmed: boolean
  timestamp: number
}

export interface HumanMarker {
  marker_id: string
  node_id: number
  x_m: number
  y_m: number
  probability: number
  activity: 'breathing' | 'moving' | 'stationary' | 'none'
  timestamp: number
}

export interface SceneState {
  mode: SystemMode
  sessionId: string | null
  plyUrl: string | null
  floorplanUrl: string | null
  nodes: Record<number, NodeInfo>
  obstructions: ObstructionZone[]
  humans: HumanMarker[]
  timeline: TimelineSnapshot[]
  phase1Progress: Record<string, number>
  phase1Message: string
  viewMode: '3d' | '2d'
  selectedSessionId: string | null
}

export interface TimelineSnapshot {
  index: number
  timestamp: number
  mode: string
}

export interface FloorplanData {
  grid: number[][]
  resolution_m: number
  origin_x_m: number
  origin_y_m: number
  grid_w: number
  grid_h: number
  room_bounds: { x_min: number; x_max: number; y_min: number; y_max: number }
  passable_zones: PassableZone[]
}

export interface PassableZone {
  label: string
  x_m: number
  y_m: number
  w_m: number
  h_m: number
}

export interface RTIGridUpdate {
  grid: number[][]
  resolution_m: number
  grid_w: number
  grid_h: number
  node_positions: Record<string, [number, number]>
}
