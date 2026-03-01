// ── Reconstruction model types ────────────────────────────────────────────────

export type Reconstruction3DModel = 'nerfstudio_splatfacto' | 'gaussian_splatting' | 'pointcloud'
export type Reconstruction2DModel = 'nerfstudio_projection' | 'neural_floorplan' | 'open3d_ransac'
export type BuildMode = '3d_only' | '2d_only' | 'both'
export type QualityPreset = 'fast' | 'medium' | 'high' | 'ultra'

export interface BuildConfig {
  build_mode: BuildMode
  model_3d: Reconstruction3DModel
  model_2d: Reconstruction2DModel
  quality: QualityPreset
}

export interface ModelInfo {
  id: string
  name: string
  description: string
  requires_gpu: boolean
  requires_colmap: boolean
  rank: number
}

export interface AvailableModelsResponse {
  models_3d: ModelInfo[]
  models_2d: ModelInfo[]
  has_gpu: boolean
  has_colmap: boolean
  has_nerfstudio: boolean
  has_gaussian_splatting: boolean
}

// ── API request/response types ────────────────────────────────────────────────

export interface UploadResponse {
  session_id: string
  status: string
  filename: string
}

export interface PipelineResponse {
  session_id: string
  status: string
  build_3d: boolean
  build_2d: boolean
  model_3d?: Reconstruction3DModel
  model_2d?: Reconstruction2DModel
  quality?: QualityPreset
}

export interface StatusResponse {
  session_id: string
  status: string
  progress: Record<string, number>
  result?: Record<string, unknown>
}

export interface SessionListItem {
  session_id: string
  status: string
  has_ply: boolean
  has_floorplan: boolean
}
