import { defineStore } from 'pinia'

/**
 * 巡护表单状态：提交失败或切换预览后返回时保留已填内容，
 * 避免网格员重复录入（FR-1.6、NFR-3.1）。
 */
export const usePatrolFormStore = defineStore('patrolForm', {
  state: () => ({
    inspector: '',
    location: '',
    remark: '',
    photos: [] as File[],
    video: null as File | null,
  }),
  actions: {
    reset() {
      this.inspector = ''
      this.location = ''
      this.remark = ''
      this.photos = []
      this.video = null
    },
  },
})