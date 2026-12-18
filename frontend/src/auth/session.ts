// 演示登录会话：令牌与用户信息保存在 localStorage
// 说明：仅用于前端路由守卫与界面展示，后端令牌存于进程内存

export interface LoginUser {
  username: string
  name: string
  role: string
}

const TOKEN_KEY = 'huanghe_token'
const USER_KEY = 'huanghe_user'

export function saveSession(token: string, user: LoginUser): void {
  localStorage.setItem(TOKEN_KEY, token)
  localStorage.setItem(USER_KEY, JSON.stringify(user))
}

export function getToken(): string {
  return localStorage.getItem(TOKEN_KEY) || ''
}

export function getUser(): LoginUser | null {
  const raw = localStorage.getItem(USER_KEY)
  if (!raw) return null
  try {
    const user = JSON.parse(raw) as LoginUser
    return user && user.username ? user : null
  } catch {
    return null
  }
}

export function isLoggedIn(): boolean {
  return Boolean(getToken() && getUser())
}

export function clearSession(): void {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(USER_KEY)
}