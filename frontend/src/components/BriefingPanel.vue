<script setup lang="ts">
import { computed } from 'vue'
import type { BriefingView } from '@/api/types'

const props = defineProps<{ briefing: BriefingView | null }>()

const inRange = computed(() => {
  const count = props.briefing?.char_count ?? 0
  return count >= 80 && count <= 200
})
</script>

<template>
  <div v-if="briefing" class="briefing">
    <div class="head">
      <span class="title">上报简报</span>
      <el-tag :type="inRange ? 'success' : 'warning'" size="small">
        {{ briefing.char_count }} 字（要求 80～200）
      </el-tag>
      <el-tag type="info" size="small">版本 {{ briefing.version }}</el-tag>
    </div>
    <p class="text">{{ briefing.text }}</p>
    <p v-if="!inRange" class="warn">当前字数不在要求区间，可点击"重新生成文案"调整。</p>
  </div>
  <el-empty v-else description="简报尚未生成" :image-size="60" />
</template>

<style scoped>
.briefing {
  border: 1px solid #e3e8ee;
  border-radius: 8px;
  padding: 14px 16px;
  background: #fbfdfe;
}
.head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
}
.title {
  font-size: 13px;
  font-weight: 600;
  color: #1c4a63;
}
.text {
  margin: 0;
  font-size: 13.5px;
  line-height: 1.9;
  color: #1f2933;
  text-indent: 2em;
}
.warn {
  margin: 8px 0 0;
  font-size: 12px;
  color: #b9770e;
}
</style>