import { request } from './request'
import type { LoginResult, LoginUser } from './types'

/** 登录（演示账号） */
export function login(username: string, password: string): Promise<LoginResult> {
  return request<LoginResult>({
    url: '/auth/login',
    method: 'POST',
    data: { username, password },
  })
}

/** 获取当前登录用户（用于刷新后校验令牌） */
export function fetchMe(): Promise<{ user: LoginUser; expires_at: string }> {
  return request({ url: '/auth/me', method: 'GET' })
}

/** 退出登录 */
export function logout(): Promise<unknown> {
  return request({ url: '/auth/logout', method: 'POST' })
}