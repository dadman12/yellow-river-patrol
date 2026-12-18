<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { logout } from '@/api/authApi'
import { clearSession, getUser } from '@/auth/session'

const route = useRoute()
const router = useRouter()
const user = getUser()

const activePath = computed(() => route.path)

async function handleLogout(): Promise<void> {
  try {
    await logout()
  } catch {
    // 令牌已失效时仍然清理本地会话
  }
  clearSession()
  router.replace('/login')
}
</script>

<template>
  <div class="mobile-shell">
    <header class="mobile-header">
      <div class="mobile-seal">护</div>
      <div class="mobile-brand">
        <strong>黄河护哨</strong>
        <span>移动巡护采集端</span>
      </div>
      <div class="mobile-user">
        <span>{{ user?.name || '演示用户' }}</span>
        <button type="button" @click="handleLogout">退出</button>
      </div>
    </header>

    <main class="mobile-main">
      <RouterView />
    </main>

    <nav class="mobile-tabs">
      <RouterLink
        to="/m/capture"
        class="mobile-tab"
        :class="{ active: activePath.startsWith('/m/capture') }"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
          <rect x="3" y="6" width="13" height="12" rx="2" />
          <path d="M16 11l5-3v8l-5-3" />
          <circle cx="9" cy="12" r="2.2" />
        </svg>
        <span>采集</span>
      </RouterLink>
      <RouterLink
        to="/m/records"
        class="mobile-tab"
        :class="{ active: activePath.startsWith('/m/records') }"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
          <path d="M4 6h16M4 12h16M4 18h10" />
        </svg>
        <span>记录</span>
      </RouterLink>
      <RouterLink to="/dashboard" class="mobile-tab">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
          <rect x="3" y="3" width="7" height="7" rx="1.2" />
          <rect x="14" y="3" width="7" height="7" rx="1.2" />
          <rect x="3" y="14" width="7" height="7" rx="1.2" />
          <rect x="14" y="14" width="7" height="7" rx="1.2" />
        </svg>
        <span>工作台</span>
      </RouterLink>
    </nav>
  </div>
</template>

<style scoped>
.mobile-shell {
  display: flex;
  flex-direction: column;
  width: 100%;
  max-width: 640px;
  min-height: 100vh;
  margin: 0 auto;
  padding-bottom: 68px;
  background: var(--paper);
}

.mobile-header {
  position: sticky;
  top: 0;
  z-index: 20;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 14px;
  color: #f6f0e2;
  background:
    radial-gradient(circle at 92% 0%, rgba(200, 161, 91, 0.2), transparent 44%),
    linear-gradient(120deg, #12232c, #1c3d4a);
  border-bottom: 1px solid rgba(200, 161, 91, 0.26);
}

.mobile-seal {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  flex: none;
  border-radius: 6px;
  background: linear-gradient(145deg, #b8402f, #8f2b21);
  font-family: 'KaiTi', serif;
  font-size: 20px;
  font-weight: 700;
  box-shadow: inset 0 0 0 1px rgba(255, 235, 205, 0.4);
}

.mobile-brand {
  display: flex;
  flex-direction: column;
  line-height: 1.2;
}

.mobile-brand strong {
  font-family: 'KaiTi', 'Songti SC', serif;
  font-size: 17px;
  letter-spacing: 2px;
}

.mobile-brand span {
  margin-top: 2px;
  font-size: 10px;
  letter-spacing: 1px;
  color: rgba(226, 197, 140, 0.75);
}

.mobile-user {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-left: auto;
  font-size: 11px;
  color: rgba(246, 240, 226, 0.78);
}

.mobile-user button {
  padding: 3px 8px;
  border: 1px solid rgba(226, 197, 140, 0.4);
  border-radius: 999px;
  background: transparent;
  color: var(--gold-300);
  font-family: inherit;
  font-size: 11px;
}

.mobile-main {
  flex: 1;
  padding: 14px;
}

.mobile-tabs {
  position: fixed;
  bottom: 0;
  left: 50%;
  transform: translateX(-50%);
  z-index: 30;
  display: flex;
  width: 100%;
  max-width: 640px;
  border-top: 1px solid var(--line);
  background: rgba(255, 253, 249, 0.97);
  backdrop-filter: blur(8px);
}

.mobile-tab {
  display: flex;
  flex: 1;
  flex-direction: column;
  align-items: center;
  gap: 3px;
  padding: 8px 0 9px;
  color: var(--ink-400);
  font-size: 11px;
}

.mobile-tab svg {
  width: 21px;
  height: 21px;
}

.mobile-tab.active {
  color: var(--river-700);
  font-weight: 600;
}

.mobile-tab.active svg {
  color: var(--gold-700);
}
</style>