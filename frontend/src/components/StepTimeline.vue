<script setup lang="ts">
import type { StepView } from '@/api/types'

defineProps<{ steps: StepView[]; active?: string }>()

const STATUS_TEXT: Record<string, string> = {
  pending: '待执行',
  running: '执行中',
  success: '已完成',
  degraded: '已降级',
  failed: '失败',
}

const STATUS_CLASS: Record<string, string> = {
  pending: 'is-pending',
  running: 'is-running',
  success: 'is-success',
  degraded: 'is-degraded',
  failed: 'is-failed',
}
</script>

<template>
  <div class="timeline">
    <div
      v-for="step in steps"
      :key="step.seq"
      class="timeline-item"
      :class="STATUS_CLASS[step.status] || 'is-pending'"
    >
      <div class="dot">{{ step.status === 'success' ? '✓' : step.seq }}</div>
      <div class="body">
        <div class="line">
          <strong>{{ step.name }}</strong>
          <span class="status">{{ STATUS_TEXT[step.status] || step.status }}</span>
          <span v-if="step.duration_ms" class="duration">{{ step.duration_ms }} ms</span>
        </div>
        <p v-if="step.summary" class="summary">{{ step.summary }}</p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.timeline {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.timeline-item {
  display: flex;
  gap: 12px;
  align-items: flex-start;
}
.dot {
  width: 26px;
  height: 26px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 700;
  flex: none;
  background: #edf1f5;
  color: #7b8794;
}
.is-running .dot {
  background: #e3f0f6;
  color: #2f7f9e;
  animation: pulse 1.4s infinite;
}
.is-success .dot {
  background: #e8f6ee;
  color: #1e8449;
}
.is-degraded .dot {
  background: #fef5e7;
  color: #b9770e;
}
.is-failed .dot {
  background: #fdecea;
  color: #c0392b;
}
.body {
  flex: 1;
  padding-top: 2px;
}
.line {
  display: flex;
  align-items: baseline;
  gap: 10px;
}
.status {
  font-size: 12px;
  color: #7b8794;
}
.is-running .status {
  color: #2f7f9e;
}
.is-success .status {
  color: #1e8449;
}
.is-degraded .status {
  color: #b9770e;
}
.is-failed .status {
  color: #c0392b;
}
.duration {
  font-size: 12px;
  color: #9aa5b1;
  font-family: Consolas, monospace;
}
.summary {
  margin: 4px 0 0;
  font-size: 12px;
  color: #52606d;
}
@keyframes pulse {
  0%,
  100% {
    box-shadow: 0 0 0 0 rgba(47, 127, 158, 0.35);
  }
  50% {
    box-shadow: 0 0 0 6px rgba(47, 127, 158, 0.05);
  }
}
</style>