<script setup lang="ts">
import { computed } from 'vue'

// 隐患类别排行：采用黄河赭金与贺兰墨蓝色系
interface CategoryItem {
  name: string
  count: number
}

const props = defineProps<{ items: CategoryItem[] }>()

const maxCount = computed(() => Math.max(1, ...props.items.map((item) => item.count)))

const BAR_COLORS = ['#234556', '#3d6b7d', '#a9743f', '#c8a15b', '#a8322a', '#7d8f97']

function width(value: number): string {
  return `${Math.max(7, Math.round((value / maxCount.value) * 100))}%`
}
</script>

<template>
  <div v-if="props.items.length" class="rank">
    <div v-for="(item, index) in props.items" :key="item.name" class="rank-row">
      <span class="rank-name">{{ item.name }}</span>
      <div class="track">
        <div
          class="fill"
          :style="{ width: width(item.count), background: BAR_COLORS[index % BAR_COLORS.length] }"
        ></div>
      </div>
      <span class="rank-count">{{ item.count }}</span>
    </div>
  </div>
  <el-empty v-else description="暂无隐患数据" :image-size="56" />
</template>

<style scoped>
.rank {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding-top: 4px;
}

.rank-row {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 12px;
}

.rank-name {
  width: 86px;
  flex: none;
  color: var(--ink-600);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.track {
  flex: 1;
  height: 12px;
  border-radius: 999px;
  background: #f4ecdd;
  overflow: hidden;
}

.fill {
  height: 100%;
  border-radius: 999px;
  transition: width 0.4s ease;
  box-shadow: inset 0 -1px 0 rgba(0, 0, 0, 0.08);
}

.rank-count {
  width: 26px;
  text-align: right;
  font-family: 'Georgia', serif;
  font-weight: 700;
  color: var(--ink-900);
}
</style>