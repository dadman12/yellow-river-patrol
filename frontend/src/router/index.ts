import { createRouter, createWebHistory } from 'vue-router'
import { isLoggedIn } from '@/auth/session'

// 路由懒加载：登录页与工作台为首屏，其余页面按需加载
const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/login',
      name: 'login',
      component: () => import('@/views/LoginView.vue'),
      meta: { public: true },
    },
    {
      path: '/',
      // 手机访问根路径直接进入移动采集，PC 进入工作台
      redirect: () => (window.innerWidth < 720 ? '/m/capture' : '/dashboard'),
    },
    {
      path: '/dashboard',
      name: 'dashboard',
      component: () => import('@/views/Dashboard.vue'),
    },
    {
      path: '/submit',
      name: 'submit',
      component: () => import('@/views/PatrolForm.vue'),
    },
    {
      path: '/live',
      name: 'live',
      component: () => import('@/views/LiveView.vue'),
    },
    {
      path: '/result/:id',
      name: 'result',
      component: () => import('@/views/ResultView.vue'),
    },
    {
      path: '/records',
      name: 'records',
      component: () => import('@/views/RecordList.vue'),
    },
    {
      path: '/records/:id',
      name: 'record-detail',
      component: () => import('@/views/RecordDetail.vue'),
    },
    {
      path: '/regulations',
      name: 'regulations',
      component: () => import('@/views/RegulationLibrary.vue'),
    },
    // 移动端采集（手机浏览器 / Android APK）
    {
      path: '/m',
      component: () => import('@/views/mobile/MobileLayout.vue'),
      children: [
        { path: '', redirect: '/m/capture' },
        {
          path: 'capture',
          name: 'mobile-capture',
          component: () => import('@/views/mobile/MobileCapture.vue'),
        },
        {
          path: 'records',
          name: 'mobile-records',
          component: () => import('@/views/mobile/MobileRecords.vue'),
        },
        {
          path: 'result/:id',
          name: 'mobile-result',
          component: () => import('@/views/mobile/MobileResult.vue'),
        },
      ],
    },
  ],
  scrollBehavior: () => ({ top: 0 }),
})

/** 路由守卫：未登录只能访问登录页；已登录访问登录页时回到工作台。 */
router.beforeEach((to) => {
  if (to.meta.public) {
    return isLoggedIn() && to.path === '/login' ? '/dashboard' : true
  }
  if (!isLoggedIn()) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
  return true
})

export default router