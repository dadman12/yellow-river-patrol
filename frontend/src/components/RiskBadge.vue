<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ level?: string; size?: 'small' | 'default' | 'large' }>()

// 等级色值集中定义，避免散落（NFR-3.2）
const COLORS: Record<string, { bg: string; fg: string; hint: string }> = {
  高: { bg: '#fdecea', fg: '#c0392b', hint: '高风险：需立即上报并限期整改' },
  中: { bg: '#fef5e7', fg: '#b9770e', hint: '中风险：纳入清单跟踪整改' },
  低: { bg: '#fcf3cf', fg: '#9a7d0a', hint: '低风险：现场提醒并做好记录' },
  无: { bg: '#eaf2f8', fg: '#52606d', hint: '未发现明显隐患' },
}

const color = computed(() => COLORS[props.level || '无'] || COLORS['无'])
const sizeClass = computed(() => `badge-${props.size || 'default'}`)
</script>

<template>
  <el-tooltip :content="color.hint" placement="top">
    <span class="risk-badge" :class="sizeClass" :style="{ background: color.bg, color: color.fg }">
      {{ level || '未知' }}风险
    </span>
  </el-tooltip>
</template>

<style scoped>
.risk-badge {
  display: inline-flex;
  align-items: center;
  border-radius: 999px;
  font-weight: 600;
  letter-spacing: 0.5px;
  white-space: nowrap;
}
.badge-small {
  padding: 1px 10px;
  font-size: 12px;
}
.badge-default {
  padding: 3px 14px;
  font-size: 14px;
}
.badge-large {
  padding: 6px 20px;
  font-size: 18px;
}
</style>