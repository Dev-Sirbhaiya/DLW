/**
 * WebSocket client singleton with typed message bus and auto-reconnect
 */
import { useSceneStore } from '../store/sceneStore'
import { useWSStore } from '../store/wsStore'
import type { NodeInfo } from '../types/scene'

const WS_URL = `ws://${window.location.host}/ws/updates`

let ws: WebSocket | null = null
let reconnectTimer: ReturnType<typeof setTimeout> | null = null
let reconnectDelay = 1000

export function connect() {
  if (ws?.readyState === WebSocket.OPEN) return

  useWSStore.getState().setReconnecting(ws !== null)
  ws = new WebSocket(WS_URL)

  ws.onopen = () => {
    console.log('[WS] Connected')
    useWSStore.getState().setConnected(true)
    useWSStore.getState().setReconnecting(false)
    reconnectDelay = 1000
  }

  ws.onclose = () => {
    console.log('[WS] Disconnected — reconnecting...')
    useWSStore.getState().setConnected(false)
    scheduleReconnect()
  }

  ws.onerror = (err) => {
    console.error('[WS] Error', err)
  }

  ws.onmessage = (event) => {
    try {
      const msg = JSON.parse(event.data)
      handleMessage(msg)
    } catch {
      console.warn('[WS] Failed to parse message')
    }
  }
}

function scheduleReconnect() {
  if (reconnectTimer) clearTimeout(reconnectTimer)
  reconnectTimer = setTimeout(() => {
    connect()
    reconnectDelay = Math.min(reconnectDelay * 1.5, 10000)
  }, reconnectDelay)
}

function handleMessage(msg: Record<string, unknown>) {
  const store = useSceneStore.getState()
  const type = msg.type as string

  switch (type) {
    case 'init': {
      if (msg.mode) store.setMode(msg.mode as any)
      if (msg.session_id && msg.ply_url) {
        store.setBaseline(
          msg.session_id as string,
          msg.ply_url as string,
          msg.floorplan_url as string | null
        )
      }
      if (Array.isArray(msg.nodes)) {
        store.updateNodes(msg.nodes as NodeInfo[])
      }
      if (Array.isArray(msg.obstructions) && Array.isArray(msg.humans)) {
        store.updateOverlays(msg.obstructions as any, msg.humans as any)
      }
      break
    }

    case 'mode_change':
      store.setMode(msg.mode as any)
      break

    case 'baseline_ready':
      store.setBaseline(
        msg.session_id as string,
        msg.ply_url as string,
        msg.floorplan_url as string | null
      )
      // Fetch floor plan data
      if (msg.floorplan_url) {
        fetchFloorplan(msg.floorplan_url as string)
      }
      break

    case 'phase1_progress':
      store.setPhase1Progress(
        msg.stage as string,
        msg.pct as number,
        msg.message as string | undefined
      )
      break

    case 'scene_update':
      store.updateOverlays(msg.obstructions as any[], msg.humans as any[])
      store.addTimelineSnapshot({
        index: store.timeline.length,
        timestamp: msg.timestamp as number,
        mode: store.mode,
      })
      break

    case 'node_connected':
      store.addNode({
        node_id: msg.node_id as number,
        ip: msg.ip as string,
        status: 'connected',
        last_seen: Date.now() / 1000,
        position_x: 0,
        position_y: 0,
        baseline_quality: 'uncalibrated',
      })
      break

    case 'node_disconnected':
      store.removeNode(msg.node_id as number)
      break

    case 'node_position_updated':
      store.updateNodePosition(
        msg.node_id as number,
        msg.x_m as number,
        msg.y_m as number
      )
      break

    case 'calibration_started':
      store.addNode({
        ...useSceneStore.getState().nodes[msg.node_id as number],
        status: 'calibrating',
      } as NodeInfo)
      break

    case 'calibration_complete':
      store.addNode({
        ...useSceneStore.getState().nodes[msg.node_id as number],
        status: 'active',
        baseline_quality: msg.baseline_quality as string,
      } as NodeInfo)
      break

    case 'ply_updated':
      // Backend confirmed a zone and regenerated current.ply — reload the point cloud
      store.setPlyUrl(msg.ply_url as string)
      break

    case 'rti_grid_update':
      // Fallback mode: update 2D spatial map directly
      // Handled by FloorPlanView via store
      break
  }
}

async function fetchFloorplan(url: string) {
  try {
    const res = await fetch(url)
    if (res.ok) {
      const data = await res.json()
      useSceneStore.getState().setFloorplan(data)
    }
  } catch (e) {
    console.warn('[WS] Failed to fetch floorplan:', e)
  }
}

export function send(msg: Record<string, unknown>) {
  if (ws?.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify(msg))
  }
}

export function disconnect() {
  if (reconnectTimer) clearTimeout(reconnectTimer)
  ws?.close()
}
