import { useState, useCallback } from 'react'
import { api } from '../services/api'

export function useFileUpload() {
  const [uploading, setUploading] = useState(false)
  const [uploadPct, setUploadPct] = useState(0)
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const upload = useCallback(async (file: File) => {
    setUploading(true)
    setError(null)
    setUploadPct(0)
    try {
      const res = await api.uploadVideo(file, setUploadPct)
      setSessionId(res.session_id)
      return res.session_id
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? 'Upload failed')
      return null
    } finally {
      setUploading(false)
    }
  }, [])

  return { upload, uploading, uploadPct, sessionId, error }
}
