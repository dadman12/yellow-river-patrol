import { request } from './request'
import type {
  ApiResponse,
  LedgerResult,
  PatrolAccepted,
  PatrolDetail,
  PatrolSummary,
  VideoAnalysisView,
} from './types'

/** 提交巡护记录（multipart：表单 + 1～3 张照片 + 可选短视频） */
export function submitPatrol(payload: {
  inspector: string
  location: string
  remark: string
  photos: File[]
  video?: File | null
  visionModes?: string[]
}): Promise<PatrolAccepted> {
  const form = new FormData()
  form.append('inspector', payload.inspector)
  form.append('location', payload.location)
  form.append('remark', payload.remark)
  payload.photos.forEach((file) => form.append('photos', file))
  if (payload.video) {
    form.append('video', payload.video)
  }
  // 多模型并行分析：后端按「同类去重 + 冲突取高置信」合并成一份结果
  if (payload.visionModes?.length) {
    form.append('vision_modes', payload.visionModes.join(','))
  }
  return request<PatrolAccepted>({
    url: '/patrols',
    method: 'POST',
    // 不手动设置 Content-Type：交给浏览器/axios 自动生成 multipart boundary
    data: form,
  })
}

/** 记录详情（结果页与详情页共用） */
export function getPatrol(recordId: string): Promise<PatrolDetail> {
  return request<PatrolDetail>({ url: `/patrols/${recordId}`, method: 'GET' })
}

/** 分页列表（支持风险等级与点位关键字筛选） */
export function listPatrols(params: {
  risk_level?: string
  location_keyword?: string
  has_hazard?: boolean
  page: number
  page_size: number
}): Promise<{ total: number; page: number; page_size: number; items: PatrolSummary[] }> {
  return request({ url: '/patrols', method: 'GET', params })
}

/** 视频抽帧 AI 分析（可指定识别模型，不影响其他页面） */
export function analyzeVideo(recordId: string, visionMode?: string): Promise<VideoAnalysisView> {
  return request<VideoAnalysisView>({
    url: `/patrols/${recordId}/video/analyze`,
    method: 'POST',
    params: visionMode ? { vision_mode: visionMode } : undefined,
    // 逐帧识别最坏 4 帧 × 30～60 秒，单独放宽超时，避免前端先断
    timeout: 300000,
  })
}

/** 保存人工研判结论 */
export function reviewVideo(recordId: string, conclusion: string): Promise<VideoAnalysisView> {
  return request<VideoAnalysisView>({
    url: `/patrols/${recordId}/video/review`,
    method: 'POST',
    data: { conclusion, operator: '演示用户' },
  })
}

/** 删除巡护记录（同时清理关联文件与台账行） */
export function deletePatrol(recordId: string): Promise<{ record_id: string }> {
  return request<{ record_id: string }>({
    url: `/patrols/${recordId}`,
    method: 'DELETE',
  })
}

/** 人工调整风险等级 */
export function adjustRisk(recordId: string, level: string, reason: string): Promise<unknown> {
  return request({
    url: `/patrols/${recordId}/risk-adjust`,
    method: 'POST',
    data: { level, operator: '演示用户', reason },
  })
}

/** 重新生成文案 */
export function regenerate(recordId: string, target = 'all'): Promise<unknown> {
  return request({
    url: `/patrols/${recordId}/regenerate`,
    method: 'POST',
    data: { target, operator: '演示用户' },
  })
}

/** 重新检索法规 */
export function retryClauses(recordId: string): Promise<unknown> {
  return request({ url: `/patrols/${recordId}/clauses/retry`, method: 'POST' })
}

/** 写入 Excel 台账 */
export function archiveLedger(recordId: string): Promise<LedgerResult> {
  return request<LedgerResult>({ url: `/patrols/${recordId}/export/ledger`, method: 'POST' })
}

/** Word 下载地址（浏览器原生下载） */
export function wordDownloadUrl(recordId: string): string {
  return `/api/v1/patrols/${recordId}/export/word`
}

/** Excel 台账下载地址（浏览器原生下载） */
export function ledgerDownloadUrl(): string {
  return `/api/v1/patrols/export/ledger`
}

/** SSE 进度地址 */
export function progressUrl(recordId: string): string {
  return `/api/v1/patrols/${recordId}/progress`
}

export type { ApiResponse }