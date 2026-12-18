<script setup lang="ts">
import { computed } from 'vue'

// 近 7 日趋势：巡护用贺兰墨蓝，隐患用黄河赭金
interface TrendItem {
  label: string
  patrol: number
  hazard: number
}

const props = defineProps<{ items: TrendItem[] }>()

const maxValue = computed(() =>
  Math.max(1, ...props.items.map((item) => Math.max(item.patrol, item.hazard))),
)

function height(value: number): string {
  return `${Math.max(4, Math.round((value / maxValue.value) * 126))}px`
}
</script>

<template>
  <div class="trend">
    <div class="chart">
      <div v-for="item in props.items" :key="item.label" class="group">
        <div class="bars">
          <div class="bar-wrap">
            <span v-if="item.patrol" class="bar-value">{{ item.patrol }}</span>
            <div
              class="bar patrol"
              :style="{ height: height(item.patrol) }"
              :title="`${item.label} 巡护 ${item.patrol} 条`"
            ></div>
          </div>
          <div class="bar-wrap">
            <span v-if="item.hazard" class="bar-value is-hazard">{{ item.hazard }}</span>
            <div
              class="bar hazard"
              :style="{ height: height(item.hazard) }"
              :title="`${item.label} 隐患 ${item.hazard} 处`"
            ></div>
          </div>
        </div>
        <div class="label">{{ item.label }}</div>
      </div>
    </div>

    <div class="legend">
      <span><i class="swatch patrol"></i>巡护次数</span>
      <span><i class="swatch hazard"></i>隐患数量</span>
    </div>
  </div>
</template>

<style scoped>
.trend {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.chart {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 10px;
  height: 188px;
  padding: 12px 6px 0;
  border-bottom: 1px solid var(--line);
  background:
    repeating-linear-gradient(
      to top,
      transparent 0,
      transparent 44px,
      rgba(200, 161, 91, 0.1) 44px,
      rgba(200, 161, 91, 0.1) 45px
    ),
    linear-gradient(180deg, rgba(245, 236, 220, 0.42), transparent 72%);
  border-radius: 6px 6px 0 0;
}

.group {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 7px;
  height: 100%;
  justify-content: flex-end;
}

.bars {
  display: flex;
  align-items: flex-end;
  gap: 5px;
  height: 150px;
}

.bar-wrap {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: flex-end;
}

.bar-value {
  margin-bottom: 3px;
  font-family: 'Georgia', serif;
  font-size: 11px;
  font-weight: 700;
  color: var(--river-700);
}

.bar-value.is-hazard {
  color: var(--gold-700);
}

.bar {
  width: 18px;
  border-radius: 4px 4px 1px 1px;
  transition: height 0.35s ease;
}

.bar.patrol {
  background: linear-gradient(180deg, #4f7f90, #234556);
  box-shadow: 0 2px 4px rgba(35, 69, 86, 0.18);
}

.bar.hazard {
  background: linear-gradient(180deg, #dfb873, #a9743f);
  box-shadow: 0 2px 4px rgba(169, 116, 63, 0.18);
}

.label {
  font-size: 11px;
  color: var(--ink-400);
  font-family: 'Consolas', monospace;
}

.legend {
  display: flex;
  gap: 18px;
  font-size: 12px;
  color: var(--ink-600);
}

.legend span {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.swatch {
  width: 10px;
  height: 10px;
  border-radius: 2px;
  display: inline-block;
}

.swatch.patrol {
  background: #234556;
}

.swatch.hazard {
  background: #c8a15b;
}
</style>