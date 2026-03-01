import { create } from 'zustand'

interface WSStore {
  connected: boolean
  reconnecting: boolean
  setConnected: (v: boolean) => void
  setReconnecting: (v: boolean) => void
}

export const useWSStore = create<WSStore>((set) => ({
  connected: false,
  reconnecting: false,
  setConnected: (connected) => set({ connected }),
  setReconnecting: (reconnecting) => set({ reconnecting }),
}))
