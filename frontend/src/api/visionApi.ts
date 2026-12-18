import { request } from './request'

export interface VisionModeOption {
  mode: string
  label: string
  available: boolean
  note: string
}

export interface VisionModeInfo {
  current: string
  provider: string
  options: VisionModeOption[]
  weight_class_count: number
  weight_names: string[]
  vlm_configured: boolean
}

/** 查询当前识别方式与可选项 */
export function getVisionMode(): Promise<VisionModeInfo> {
  return request<VisionModeInfo>({ url: '/vision/mode', method: 'GET' })
}

/** 运行时切换识别方式（无需修改 .env / 重启） */
export function setVisionMode(mode: string): Promise<Record<string, unknown>> {
  return request<Record<string, unknown>>({
    url: '/vision/mode',
    method: 'POST',
    data: { mode },
  })
}