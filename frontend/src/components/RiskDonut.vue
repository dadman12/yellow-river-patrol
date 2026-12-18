<script setup lang="ts">
import { computed } from 'vue'

// 风险分布：颜色取自朱砂、赭金、沙金与贺兰墨蓝
const props = defineProps<{ counts: Record<string, number> }>()

const ORDER = ['高', '中', '低', '无'] as const
const COLORS: Record<string, string> = {
  高: '#a8322a',
  中: '#c07a1e',
  低: '#c8a15b',
  无: '#7d8f97',
}

const total = computed(() =>
  ORDER.reduce((sum, level) => sum + (Number(props.counts[level]) || 0), 0),
)

const segments = computed(() => {
  let cursor = 0
  return ORDER.map((level) => {
    const value = Number(props.counts[level]) || 0
    const start = cursor
    const sweep = total.value > 0 ? (value / total.value) * 360 : 0
    cursor += sweep
    return {
      level,
      value,
      percent: total.value > 0 ? Math.round((value / total.value) * 100) : 0,
      color: COLORS[level],
      start,
      end: cursor,
    }
  })
})

const gradient = computed(() => {
  if (!total.value) {
    return 'conic-gradient(#e8dfcf 0deg 360deg)'
  }
  const stops = segments.value
    .filter((segment) => segment.value > 0)
    .map((segment) => `${segment.color} ${segment.start}deg ${segment.end}deg`)
  return `conic-gradient(${stops.join(', ')})`
})
</script>

<template>
  <div class="donut-wrap">
    <div class="donut-ring">
      <div class="donut" :style="{ background: gradient }">
        <div class="donut-hole">
          <span class="donut-total">{{ total }}</span>
          <span class="donut-caption">条记录</span>
        </div>
      </div>
    </div>

    <ul class="legend">
      <li v-for="segment in segments" :key="segment.level">
        <span class="dot" :style="{ background: segment.color }"></span>
        <span class="name">{{ segment.level }}风险</span>
        <span class="value">{{ segment.value }}</span>
        <span class="percent">{{ segment.percent }}%</span>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.donut-wrap {
  display: flex;
  align-items: center;
  gap: 22px;
  flex-wrap: wrap;
}

.donut-ring {
  padding: 4px;
  border: 1px solid rgba(200, 161, 91, 0.35);
  border-radius: 50%;
  background: #fffdf9;
}

.donut {
  width: 140px;
  height: 140px;
  border-radius: 50%;
  position: relative;
  flex: none;
}

.donut-hole {
  position: absolute;
  inset: 21px;
  border-radius: 50%;
  background: #fffdf9;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  box-shadow: 0 0 0 1px rgba(200, 161, 91, 0.22);
}

.donut-total {
  font-family: 'Georgia', 'Songti SC', serif;
  font-size: 30px;
  font-weight: 700;
  color: var(--river-900);
  line-height: 1;
}

.donut-caption {
  margin-top: 5px;
  font-size: 10px;
  letter-spacing: 1px;
  color: var(--ink-400);
}

.legend {
  list-style: none;
  margin: 0;
  padding: 0;
  flex: 1;
  min-width: 158px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.legend li {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 5px 8px;
  border-radius: 5px;
  font-size: 12px;
  color: var(--ink-600);
  background: #fbf7ef;
}

.dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  flex: none;
}

.name {
  min-width: 48px;
}

.value {
  font-family: 'Georgia', serif;
  font-weight: 700;
  color: var(--ink-900);
}

.percent {
  margin-left: auto;
  color: var(--ink-400);
  font-family: 'Consolas', monospace;
}
</style>