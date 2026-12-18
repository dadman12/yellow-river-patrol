import axios, { AxiosError } from 'axios'
import type { AxiosRequestConfig } from 'axios'
import { ElMessage } from 'element-plus'
import { clearSession, getToken } from '@/auth/session'
import type { ApiResponse } from './types'

/**
 * API 基址：
 * - PC/移动端浏览器默认走同源 /api/v1（Vite 代理或后端 8000 托管）；
 * - Android APK 打包时通过 VITE_API_BASE 指向 PC 局域网地址，例如
 *   VITE_API_BASE=http://192.168.1.10:8000/api/v1
 */
export const API_BASE = (
  (import.meta.env.VITE_API_BASE as string | undefined) || '/api/v1'
).replace(/\/$/, '')

const instance = axios.create({
  baseURL: API_BASE,
  timeout: 90000,
})

// 错误码 → 中文提示（与后端 core/errors.py 保持一致）
const ERROR_TEXT: Record<string, string> = {
  AUTH_INVALID: '账号或密码错误',
  AUTH_REQUIRED: '登录状态已失效，请重新登录',
  VALIDATION_ERROR: '输入内容不符合要求，请检查后重试',
  PHOTO_REQUIRED: '请上传至少一张现场照片',
  PHOTO_FORMAT_UNSUPPORTED: '仅支持 JPG/PNG 格式照片',
  PHOTO_TOO_LARGE: '单张照片不得超过 10MB',
  PHOTO_COUNT_EXCEEDED: '最多上传 3 张照片',
  RECORD_NOT_FOUND: '记录不存在或已被移除',
  RECORD_NOT_READY: '记录处理中，请稍候',
  RECOGNITION_FAILED: '识别失败，请重试或更换照片',
  CLAUSE_RETRY_FAILED: '法规检索仍不可用，可稍后重试',
  COMPOSE_FAILED: '文案生成失败，可单独重试',
  LEDGER_LOCKED: '台账写入失败，请关闭占用文件后重试',
  STORAGE_FULL: '存储空间不足，请清理后重试',
  EXPORT_FAILED: '导出失败，请重试',
  CHAIN_TIMEOUT: '处理超时，已保留已完成结果，请重试',
  INTENT_UNCLEAR: '您是想精简简报、重写整改意见，还是查询处置流程？',
  INTERNAL_ERROR: '系统繁忙，请稍后重试',
}

export function friendlyMessage(code: string, message?: string): string {
  return ERROR_TEXT[code] || message || '操作失败，请稍后重试'
}

instance.interceptors.request.use((config) => {
  const token = getToken()
  if (token) {
    config.headers.set('Authorization', `Bearer ${token}`)
  }
  // 标记客户端来源：后端事件流与操作日志据此区分移动端/PC
  const isMobile = window.location.pathname.startsWith('/m')
  config.headers.set('X-Client', isMobile ? 'mobile' : 'pc')
  return config
})

instance.interceptors.response.use(
  (response) => {
    const body = response.data as ApiResponse<unknown>
    if (body && body.code && body.code !== 'OK' && body.code !== 'INTENT_UNCLEAR') {
      const error = new Error(friendlyMessage(body.code, body.message)) as Error & { code?: string }
      error.code = body.code
      throw error
    }
    return response
  },
  (error: AxiosError<ApiResponse<unknown>>) => {
    if (error.response?.status === 401) {
      clearSession()
      if (window.location.pathname !== '/login') {
        const redirect = encodeURIComponent(window.location.pathname + window.location.search)
        window.location.href = `/login?redirect=${redirect}`
      }
    }

    const body = error.response?.data
    const code = body?.code || 'INTERNAL_ERROR'
    const text = friendlyMessage(code, body?.message)
    ElMessage.error(text)
    return Promise.reject(new Error(text))
  },
)

export async function request<T>(config: AxiosRequestConfig): Promise<T> {
  const response = await instance.request<ApiResponse<T>>(config)
  return response.data.data
}

export default instance