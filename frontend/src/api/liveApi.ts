import { request } from './request'
import type { LiveFrameResult } from './types'

/** 上传单帧并执行实时检测（visionMode 为空时使用后端当前默认方式） */
export function detectLiveFrame(
  frame: Blob,
  frameSeq: number,
  signal?: AbortSignal,
  visionMode?: string,
): Promise<LiveFrameResult> {
  const form = new FormData()
  form.append('file', frame, `live_${frameSeq}.jpg`)
  form.append('frame_seq', String(frameSeq))
  if (visionMode) {
    form.append('vision_mode', visionMode)
  }
  return request<LiveFrameResult>({
    url: '/live/detect',
    method: 'POST',
    data: form,
    signal,
  })
}

/** 查询当前视频检测能力（真实识别 / 演示识别） */
export function liveCapabilities(): Promise<{
  provider: string
  ready: boolean
  max_frame_mb: number
  note: string
}> {
  return request({ url: '/live/capabilities', method: 'GET' })
}