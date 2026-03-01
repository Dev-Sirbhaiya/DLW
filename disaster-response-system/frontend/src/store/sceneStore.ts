import { create } from 'zustand'
import type {
  SystemMode, NodeInfo, ObstructionZone, HumanMarker,
  SceneState, TimelineSnapshot, FloorplanData
} from '../types/scene'

interface SceneActions {
  setMode: (mode: SystemMode) => void
  setBaseline: (sessionId: string, plyUrl: string, floorplanUrl: string | null) => void
  setPlyUrl: (url: string) => void
  updateNodes: (nodes: NodeInfo[]) => void
  addNode: (node: NodeInfo) => void
  removeNode: (nodeId: number) => void
  updateNodePosition: (nodeId: number, x: number, y: number) => void
  updateOverlays: (obstructions: ObstructionZone[], humans: HumanMarker[]) => void
  addTimelineSnapshot: (snapshot: TimelineSnapshot) => void
  setPhase1Progress: (stage: string, pct: number, message?: string) => void
  setViewMode: (mode: '3d' | '2d') => void
  setSelectedSession: (sessionId: string | null) => void
  setFloorplan: (data: FloorplanData | null) => void
  reset: () => void
}

const initialState: SceneState = {
  mode: 'idle',
  sessionId: null,
  plyUrl: null,
  floorplanUrl: null,
  nodes: {},
  obstructions: [],
  humans: [],
  timeline: [],
  phase1Progress: {},
  phase1Message: '',
  viewMode: '3d',
  selectedSessionId: null,
}

export interface FullStore extends SceneState, SceneActions {
  floorplanData: FloorplanData | null
}

export const useSceneStore = create<FullStore>((set) => ({
  ...initialState,
  floorplanData: null,

  setMode: (mode) => set({ mode }),

  setBaseline: (sessionId, plyUrl, floorplanUrl) =>
    set({ sessionId, plyUrl, floorplanUrl, mode: 'phase1_complete' }),

  setPlyUrl: (url) => set({ plyUrl: url }),

  updateNodes: (nodes) => {
    const nodesMap: Record<number, NodeInfo> = {}
    nodes.forEach((n) => { nodesMap[n.node_id] = n })
    set({ nodes: nodesMap })
  },

  addNode: (node) =>
    set((s) => ({ nodes: { ...s.nodes, [node.node_id]: node } })),

  removeNode: (nodeId) =>
    set((s) => {
      const nodes = { ...s.nodes }
      if (nodes[nodeId]) {
        nodes[nodeId] = { ...nodes[nodeId], status: 'offline' }
      }
      return { nodes }
    }),

  updateNodePosition: (nodeId, x, y) =>
    set((s) => ({
      nodes: {
        ...s.nodes,
        [nodeId]: s.nodes[nodeId]
          ? { ...s.nodes[nodeId], position_x: x, position_y: y }
          : s.nodes[nodeId],
      }
    })),

  updateOverlays: (obstructions, humans) =>
    set({ obstructions, humans }),

  addTimelineSnapshot: (snapshot) =>
    set((s) => ({
      timeline: [...s.timeline.slice(-3599), snapshot]
    })),

  setPhase1Progress: (stage, pct, message) =>
    set((s) => ({
      phase1Progress: { ...s.phase1Progress, [stage]: pct },
      phase1Message: message ?? s.phase1Message,
    })),

  setViewMode: (viewMode) => set({ viewMode }),

  setSelectedSession: (selectedSessionId) => set({ selectedSessionId }),

  setFloorplan: (floorplanData) => set({ floorplanData }),

  reset: () => set({ ...initialState, floorplanData: null }),
}))
