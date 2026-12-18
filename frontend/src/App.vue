<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElNotification } from 'element-plus'
import { listPatrols } from '@/api/patrolApi'
import { logout } from '@/api/authApi'
import { API_BASE } from '@/api/request'
import { clearSession, getUser, isLoggedIn } from '@/auth/session'
import { useSyncStore } from '@/stores/sync'
import type { LoginUser } from '@/api/types'

const route = useRoute()
const router = useRouter()
const syncStore = useSyncStore()

const user = ref<LoginUser | null>(getUser())
const highRiskCount = ref(0)
const lastAlertRefresh = ref('')
let alertTimer = 0
let eventSource: EventSource | null = null

const isLoginPage = computed(() => route.path === '/login')
const isMobilePage = computed(() => route.path.startsWith('/m'))
// 登录页与移动采集页使用独立布局，不渲染 PC 侧栏
const isStandalone = computed(() => isLoginPage.value || isMobilePage.value)

const activeMenu = computed(() => {
  if (route.path.startsWith('/records')) return '/records'
  if (route.path.startsWith('/submit')) return '/submit'
  if (route.path.startsWith('/live')) return '/live'
  if (route.path.startsWith('/regulations')) return '/regulations'
  return '/dashboard'
})

const PAGE_TITLES: Record<string, string> = {
  '/dashboard': '巡护工作台',
  '/submit': '巡护上报',
  '/live': '视频巡护',
  '/records': '记录台账',
  '/regulations': '法规库',
}

const currentTitle = computed(() => PAGE_TITLES[activeMenu.value] || '巡护工作台')

// 除工作台外，所有 PC 业务页都提供统一返回入口
const canGoBack = computed(() => !isStandalone.value && route.path !== '/dashboard')

function handleBack(): void {
  // 优先回到上一页；直接用链接打开没有历史时回工作台
  if (window.history.state?.back) {
    router.back()
    return
  }
  router.push('/dashboard')
}

const todayText = computed(() => {
  const now = new Date()
  const week = ['日', '一', '二', '三', '四', '五', '六'][now.getDay()]
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(
    now.getDate(),
  ).padStart(2, '0')}　星期${week}`
})

async function refreshAlerts(): Promise<void> {
  if (!isLoggedIn()) return
  try {
    const data = await listPatrols({ page: 1, page_size: 1, risk_level: '高' })
    highRiskCount.value = data.total
    lastAlertRefresh.value = new Date().toLocaleTimeString('zh-CN', { hour12: false })
  } catch {
    // 预警获取失败不打断页面使用
  }
}

function goHighRisk(): void {
  router.push({ path: '/records', query: { risk: '高' } })
}

/** 订阅全局事件：移动端提交后 PC 端即时刷新并弹出提醒。 */
function connectEvents(): void {
  if (eventSource || !isLoggedIn() || isLoginPage.value || isMobilePage.value) return

  eventSource = new EventSource(`${API_BASE}/events`)

  eventSource.addEventListener('patrol.created', (event) => {
    const data = JSON.parse((event as MessageEvent).data || '{}')
    syncStore.push(data)
    ElNotification({
      title: data.source === 'mobile' ? '收到移动端巡护上报' : '收到新的巡护上报',
      message: `${data.location || '未填写点位'} · ${data.inspector || ''}`,
      type: 'success',
      duration: 4500,
      position: 'bottom-right',
    })
    refreshAlerts()
  })

  eventSource.addEventListener('patrol.finished', (event) => {
    const data = JSON.parse((event as MessageEvent).data || '{}')
    syncStore.push(data)
    refreshAlerts()
  })

  eventSource.addEventListener('patrol.deleted', (event) => {
    const data = JSON.parse((event as MessageEvent).data || '{}')
    syncStore.push(data)
    ElNotification({
      title: '巡护记录已删除',
      message: `${data.location || '未填写点位'} · ${data.work_order_no || ''}`,
      type: 'warning',
      duration: 3500,
      position: 'bottom-right',
    })
    refreshAlerts()
  })

  eventSource.onerror = () => {
    // EventSource 浏览器会自动重连，无需手动处理
  }
}

function disconnectEvents(): void {
  if (eventSource) {
    eventSource.close()
    eventSource = null
  }
}

async function handleLogout(): Promise<void> {
  try {
    await logout()
  } catch {
    // 令牌可能已失效，仍然执行本地清理
  }
  disconnectEvents()
  clearSession()
  user.value = null
  router.replace('/login')
}

watch(
  () => route.path,
  () => {
    user.value = getUser()
    if (isLoggedIn()) refreshAlerts()
    if (isLoginPage.value || isMobilePage.value || !isLoggedIn()) {
      disconnectEvents()
    } else {
      connectEvents()
    }
  },
)

onMounted(() => {
  refreshAlerts()
  connectEvents()
  alertTimer = window.setInterval(refreshAlerts, 60000)
})

onUnmounted(() => {
  window.clearInterval(alertTimer)
  disconnectEvents()
})
</script>

<template>
  <!-- 登录页 / 移动采集页：独立全屏布局 -->
  <RouterView v-if="isStandalone" />

  <!-- 业务页：左侧导航 + 右侧内容 -->
  <div v-else class="app-shell">
    <aside class="app-sidebar">
      <div class="sidebar-brand">
        <div class="sidebar-seal">护</div>
        <div class="brand-copy">
          <strong>黄河护哨</strong>
          <span>宁夏沿黄生态网格员<br />巡护智能体</span>
        </div>
      </div>

      <nav class="sidebar-nav">
        <RouterLink to="/dashboard" :class="{ active: activeMenu === '/dashboard' }">
          <svg class="menu-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
            <rect x="3" y="3" width="7.5" height="7.5" rx="1.2" />
            <rect x="13.5" y="3" width="7.5" height="7.5" rx="1.2" />
            <rect x="3" y="13.5" width="7.5" height="7.5" rx="1.2" />
            <rect x="13.5" y="13.5" width="7.5" height="7.5" rx="1.2" />
          </svg>
          <span>巡护工作台</span>
        </RouterLink>
        <RouterLink to="/submit" :class="{ active: activeMenu === '/submit' }">
          <svg class="menu-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
            <path d="M5 4h10l4 4v12H5z" />
            <path d="M9 12h6M9 16h6M9 8h3" />
          </svg>
          <span>巡护上报</span>
        </RouterLink>
        <RouterLink to="/live" :class="{ active: activeMenu === '/live' }">
          <svg class="menu-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
            <rect x="2.5" y="6" width="13" height="12" rx="2" />
            <path d="M15.5 11l6-3.5v9L15.5 13" />
            <circle cx="9" cy="12" r="2.4" />
          </svg>
          <span>视频巡护</span>
        </RouterLink>
        <RouterLink to="/records" :class="{ active: activeMenu === '/records' }">
          <svg class="menu-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
            <path d="M4 6h16M4 12h16M4 18h10" />
            <circle cx="2.4" cy="6" r="0.9" fill="currentColor" />
            <circle cx="2.4" cy="12" r="0.9" fill="currentColor" />
            <circle cx="2.4" cy="18" r="0.9" fill="currentColor" />
          </svg>
          <span>记录台账</span>
        </RouterLink>
        <RouterLink to="/regulations" :class="{ active: activeMenu === '/regulations' }">
          <svg class="menu-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
            <path d="M4 5.5A2.5 2.5 0 016.5 3H20v15H6.5A2.5 2.5 0 004 20.5z" />
            <path d="M8 7h8M8 11h8M8 15h5" />
          </svg>
          <span>法规库</span>
        </RouterLink>
      </nav>

      <div class="sidebar-landscape" aria-hidden="true">
        <svg viewBox="0 0 400 130" preserveAspectRatio="none">
          <path
            d="M0 122 L0 96 L36 62 L66 80 L100 44 L132 72 L164 34 L196 62 L224 46 L256 82 L286 56 L316 86 L348 64 L400 92 L400 130 Z"
            fill="rgba(226, 197, 140, 0.08)"
          />
          <path
            d="M0 126 L0 108 L50 84 L86 98 L126 70 L160 92 L202 66 L242 96 L280 78 L324 104 L362 86 L400 100 L400 130 Z"
            fill="rgba(200, 161, 91, 0.16)"
          />
          <path
            d="M-12 104 C 54 72, 104 116, 174 88 S 292 58, 412 94"
            stroke="rgba(200, 161, 91, 0.55)"
            stroke-width="2.2"
            fill="none"
          />
        </svg>
        <div class="landscape-caption">贺兰山下 · 黄河岸边</div>
      </div>

      <div class="sidebar-meta">参赛演示版本 v1.0 · 数据仅存本机</div>
    </aside>

    <div class="app-body">
      <div class="demo-banner">演示模式：无账号鉴权，数据仅存于本机</div>

      <header class="app-topbar">
        <div class="topbar-left">
          <el-button v-if="canGoBack" text size="small" class="back-btn" @click="handleBack">
            ← 返回
          </el-button>
          <span class="title-ornament"></span>
          <span class="topbar-title">{{ currentTitle }}</span>
          <span class="topbar-date">{{ todayText }}</span>
        </div>
        <div class="topbar-right">
          <el-button text size="small" class="mobile-entry" @click="router.push('/m/capture')">
            移动采集
          </el-button>
          <button class="alert-btn" type="button" @click="goHighRisk">
            <span class="alert-text">高风险预警</span>
            <span class="alert-count" :class="{ 'is-zero': !highRiskCount }">
              {{ highRiskCount }}
            </span>
          </button>
          <span class="refresh-note">刷新 {{ lastAlertRefresh || '—' }}</span>

          <div class="user-box">
            <span class="user-avatar">{{ (user?.name || '演').slice(0, 1) }}</span>
            <div class="user-meta">
              <strong>{{ user?.name || '演示用户' }}</strong>
              <span>{{ user?.role || '演示角色' }}</span>
            </div>
            <el-button text size="small" class="logout-btn" @click="handleLogout">退出</el-button>
          </div>
        </div>
      </header>

      <main class="app-main">
        <RouterView />
      </main>

      <footer class="app-footer">
        <span class="footer-theme">塞上江南 · 天下黄河富宁夏</span>
        <span>识别 → 检索 → 分级 → 工单 → 导出　｜　参赛演示版本 · 数据仅存本机</span>
      </footer>
    </div>
  </div>
</template>