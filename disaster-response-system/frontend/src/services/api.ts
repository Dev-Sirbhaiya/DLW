/**
 * Typed REST API client
 */
import axios from 'axios'
import type {
  UploadResponse, PipelineResponse, StatusResponse, SessionListItem,
  BuildConfig, AvailableModelsResponse,
} from '../types/api'

const BASE = '/api'

export const api = {
  // ── Video / Phase 1 ─────────────────────────────────────────────────────
  async uploadVideo(file: File, onProgress?: (pct: number) => void): Promise<UploadResponse> {
    const form = new FormData()
    form.append('file', file)
    const res = await axios.post(`${BASE}/video/upload`, form, {
      onUploadProgress: (e) => {
        if (onProgress && e.total) onProgress(Math.round((e.loaded / e.total) * 100))
      },
    })
    return res.data
  },

  /** Full build with explicit config (POST body) */
  async buildWithConfig(sessionId: string, config: BuildConfig): Promise<PipelineResponse> {
    const res = await axios.post(`${BASE}/video/build/${sessionId}`, config)
    return res.data
  },

  async build3D(sessionId: string, model3d?: string, quality?: string): Promise<PipelineResponse> {
    const params = new URLSearchParams()
    if (model3d) params.set('model_3d', model3d)
    if (quality) params.set('quality', quality)
    const qs = params.toString() ? `?${params.toString()}` : ''
    const res = await axios.post(`${BASE}/video/build-3d/${sessionId}${qs}`)
    return res.data
  },

  async build2D(sessionId: string, model2d?: string, quality?: string): Promise<PipelineResponse> {
    const params = new URLSearchParams()
    if (model2d) params.set('model_2d', model2d)
    if (quality) params.set('quality', quality)
    const qs = params.toString() ? `?${params.toString()}` : ''
    const res = await axios.post(`${BASE}/video/build-2d/${sessionId}${qs}`)
    return res.data
  },

  async buildBoth(
    sessionId: string,
    model3d?: string,
    model2d?: string,
    quality?: string,
  ): Promise<PipelineResponse> {
    const params = new URLSearchParams()
    if (model3d) params.set('model_3d', model3d)
    if (model2d) params.set('model_2d', model2d)
    if (quality) params.set('quality', quality)
    const qs = params.toString() ? `?${params.toString()}` : ''
    const res = await axios.post(`${BASE}/video/build-both/${sessionId}${qs}`)
    return res.data
  },

  /** Get available reconstruction models and system capabilities */
  async getAvailableModels(): Promise<AvailableModelsResponse> {
    const res = await axios.get(`${BASE}/video/models`)
    return res.data
  },

  async getVideoStatus(sessionId: string): Promise<StatusResponse> {
    const res = await axios.get(`${BASE}/video/status/${sessionId}`)
    return res.data
  },

  async captureWebcam(cameraIndex = 0, durationSeconds = 30): Promise<{ session_id: string }> {
    const res = await axios.post(
      `${BASE}/video/webcam/capture?camera_index=${cameraIndex}&duration_seconds=${durationSeconds}`
    )
    return res.data
  },

  // ── Camera ──────────────────────────────────────────────────────────────
  async listCameras() {
    const res = await axios.get(`${BASE}/camera/list`)
    return res.data
  },

  // ── ESP32 ───────────────────────────────────────────────────────────────
  async getNodes() {
    const res = await axios.get(`${BASE}/esp32/nodes`)
    return res.data.nodes
  },

  async setNodePosition(nodeId: number, xM: number, yM: number) {
    await axios.post(`${BASE}/esp32/nodes/${nodeId}/position`, {
      node_id: nodeId, x_m: xM, y_m: yM,
    })
  },

  async calibrateNode(nodeId: number) {
    const res = await axios.post(`${BASE}/esp32/calibrate`, { node_id: nodeId })
    return res.data
  },

  async calibrateAll() {
    const res = await axios.post(`${BASE}/esp32/calibrate-all`)
    return res.data
  },

  async setRoomSize(widthM: number, heightM: number) {
    await axios.put(`${BASE}/esp32/room-size?width_m=${widthM}&height_m=${heightM}`)
  },

  // ── Model / Scene ────────────────────────────────────────────────────────
  async getCurrentState() {
    const res = await axios.get(`${BASE}/model/current`)
    return res.data
  },

  async getTimeline() {
    const res = await axios.get(`${BASE}/model/timeline`)
    return res.data
  },

  async getTimelineSnapshot(index: number) {
    const res = await axios.get(`${BASE}/model/timeline/${index}`)
    return res.data
  },

  // ── Sessions ─────────────────────────────────────────────────────────────
  async listSessions(): Promise<SessionListItem[]> {
    const res = await axios.get(`${BASE}/sessions`)
    return res.data.sessions
  },

  async loadSession(sessionId: string) {
    const res = await axios.post(`${BASE}/sessions/${sessionId}/load`)
    return res.data
  },

  async deleteSession(sessionId: string) {
    await axios.delete(`${BASE}/sessions/${sessionId}`)
  },

  // ── Health ────────────────────────────────────────────────────────────────
  async health() {
    const res = await axios.get(`${BASE}/health`)
    return res.data
  },
}
