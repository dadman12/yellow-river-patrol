import { defineStore } from 'pinia'

/**
 * 实时同步状态：App 订阅 SSE 后写入版本号，
 * 工作台/台账监听版本变化即可自动刷新，无需轮询。
 */
export const useSyncStore = defineStore('sync', {
  state: () => ({
    version: 0,
    lastEvent: null as Record<string, unknown> | null,
    lastType: '',
  }),
  actions: {
    push(event: Record<string, unknown>) {
      this.lastEvent = event
      this.lastType = String(event.type || '')
      this.version += 1
    },
  },
})