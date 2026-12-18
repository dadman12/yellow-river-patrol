import { API_BASE } from './request'

const API_PREFIX = '/api/v1'

/**
 * 把后端返回的媒体地址（/api/v1/files/...）改写为当前部署可访问的地址。
 *
 * - 浏览器同源访问时 API_BASE 为 /api/v1，原样返回；
 * - APK / 跨域部署时 API_BASE 为 http://host:8000/api/v1，补上主机前缀，
 *   避免 <img>/<video> 把相对路径拼到 WebView 自身的 origin 上导致裂图。
 */
export function fileUrl(path: string | null | undefined): string {
  if (!path) return ''
  if (/^(https?:|data:|blob:)/i.test(path)) return path
  if (!path.startsWith(API_PREFIX)) return path

  const origin = API_BASE.slice(0, -API_PREFIX.length)
  return `${origin}${path}`
}