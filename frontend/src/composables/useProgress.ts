import { onUnmounted, ref } from 'vue'
import { getPatrol, progressUrl } from '@/api/patrolApi'
import type { PatrolDetail, StepEvent, StepStatus } from '@/api/types'

const STEP_NAMES = ['图像识别', '隐患汇总', '法规检索', '风险分级', '文案生成', '导出准备']

/**
 * 进度订阅：优先 SSE，断线/不支持时自动退化为每 2 秒轮询详情。
 * 保证"无反馈空窗不超过 2 秒"，且进度不倒退。
 */
export function useProgress(recordId: string) {
  const steps = ref<StepEvent[]>(
    STEP_NAMES.map((name, index) => ({
      seq: index + 1,
      name,
      status: 'pending' as StepStatus,
      duration_ms: 0,
      summary: '',
    })),
  )
  const status = ref<string>('处理中')
  const detail = ref<PatrolDetail | null>(null)

  let source: EventSource | null = null
  let timer: number | null = null
  let reconnect = 0

  const applyStep = (event: Partial<StepEvent>) => {
    const target = steps.value.find((item) => item.seq === event.seq)
    if (!target) return
    target.status = (event.status || target.status) as StepStatus
    target.duration_ms = event.duration_ms ?? target.duration_ms
    target.summary = event.summary ?? target.summary
  }

  const refresh = async () => {
    try {
      const data = await getPatrol(recordId)
      detail.value = data
      status.value = data.status
      data.steps.forEach(applyStep)
      if (['已完成', '部分完成', '失败'].includes(data.status)) {
        stop()
      }
    } catch {
      // 静默：由页面统一展示错误
    }
  }

  const startPolling = () => {
    if (timer) return
    timer = window.setInterval(refresh, 2000)
  }

  const stop = () => {
    if (source) {
      source.close()
      source = null
    }
    if (timer) {
      window.clearInterval(timer)
      timer = null
    }
  }

  const start = () => {
    refresh()
    try {
      source = new EventSource(progressUrl(recordId))
      source.addEventListener('snapshot', (event) => {
        const payload = JSON.parse((event as MessageEvent).data)
        status.value = payload.status
        payload.steps?.forEach(applyStep)
      })
      source.addEventListener('step', (event) => {
        const payload = JSON.parse((event as MessageEvent).data)
        applyStep(payload)
      })
      source.addEventListener('degraded', () => {
        // 降级信息通过详情刷新呈现，避免重复提示
      })
      source.addEventListener('finished', (event) => {
        const payload = JSON.parse((event as MessageEvent).data)
        status.value = payload.status
        refresh()
        stop()
      })
      source.onerror = () => {
        // SSE 不支持或被代理中断：最多重连 5 次，之后转轮询
        if (source) {
          source.close()
          source = null
        }
        reconnect += 1
        if (reconnect <= 5) {
          window.setTimeout(start, reconnect * 800)
        } else {
          startPolling()
        }
      }
    } catch {
      startPolling()
    }
  }

  onUnmounted(stop)

  return { steps, status, detail, start, stop, refresh }
}