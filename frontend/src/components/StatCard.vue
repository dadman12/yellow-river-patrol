<script setup lang="ts">
// 工作台统计卡片：黄河赭金 + 贺兰墨蓝，右上角岩画太阳水印
type Tone = 'primary' | 'danger' | 'warning' | 'success' | 'neutral'

const props = defineProps<{
  label: string
  value: number | string
  hint?: string
  tone?: Tone
  mark?: string
}>()

const TONE_CLASS: Record<Tone, string> = {
  primary: 'tone-primary',
  danger: 'tone-danger',
  warning: 'tone-warning',
  success: 'tone-success',
  neutral: 'tone-neutral',
}
</script>

<template>
  <div class="stat-card" :class="TONE_CLASS[props.tone || 'primary']">
    <div class="stat-mark">{{ props.mark || '·' }}</div>

    <div class="stat-body">
      <div class="stat-value">{{ props.value }}</div>
      <div class="stat-label">{{ props.label }}</div>
      <div v-if="props.hint" class="stat-hint">{{ props.hint }}</div>
    </div>

    <!-- 贺兰山岩画太阳纹 -->
    <svg class="stat-watermark" viewBox="0 0 100 100" aria-hidden="true">
      <circle cx="50" cy="50" r="17" fill="none" stroke="currentColor" stroke-width="1.6" />
      <circle cx="50" cy="50" r="4" fill="currentColor" />
      <g stroke="currentColor" stroke-width="1.6">
        <line x1="50" y1="20" x2="50" y2="9" />
        <line x1="50" y1="80" x2="50" y2="91" />
        <line x1="20" y1="50" x2="9" y2="50" />
        <line x1="80" y1="50" x2="91" y2="50" />
        <line x1="29" y1="29" x2="21" y2="21" />
        <line x1="71" y1="29" x2="79" y2="21" />
        <line x1="29" y1="71" x2="21" y2="79" />
        <line x1="71" y1="71" x2="79" y2="79" />
      </g>
    </svg>

    <div class="stat-wave"></div>
  </div>
</template>

<style scoped>
.stat-card {
  position: relative;
  display: flex;
  align-items: flex-start;
  gap: 14px;
  overflow: hidden;
  padding: 18px 18px 16px;
  border: 1px solid var(--line);
  border-left: 3px solid currentColor;
  border-radius: var(--radius);
  background: linear-gradient(160deg, #fffdf9, #fdf8ef);
  box-shadow: 0 10px 24px rgba(74, 66, 56, 0.06);
  cursor: pointer;
  transition: transform 0.18s ease, box-shadow 0.18s ease;
}

.stat-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 14px 30px rgba(74, 66, 56, 0.12);
}

.stat-mark {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  flex: none;
  border: 1px solid currentColor;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.55);
  color: currentColor;
  font-family: 'KaiTi', 'STKaiti', 'Songti SC', serif;
  font-size: 19px;
  font-weight: 700;
  opacity: 0.92;
}

.stat-body {
  min-width: 0;
}

.stat-value {
  font-family: 'Georgia', 'Times New Roman', 'Songti SC', serif;
  font-size: 30px;
  font-weight: 700;
  line-height: 1.1;
  color: currentColor;
}

.stat-label {
  margin-top: 4px;
  font-size: 13px;
  letter-spacing: 0.5px;
  color: var(--ink-700);
}

.stat-hint {
  margin-top: 3px;
  font-size: 11px;
  color: var(--ink-400);
}

.stat-watermark {
  position: absolute;
  top: -10px;
  right: -12px;
  width: 92px;
  height: 92px;
  color: var(--gold-500);
  opacity: 0.12;
}

.stat-wave {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: 3px;
  background: linear-gradient(90deg, currentColor, rgba(200, 161, 91, 0.15));
  opacity: 0.45;
}

.tone-primary {
  color: var(--river-700);
}

.tone-danger {
  color: var(--seal-red);
}

.tone-warning {
  color: var(--gold-700);
}

.tone-success {
  color: var(--success);
}

.tone-neutral {
  color: #6b6153;
}
</style>