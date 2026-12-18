<script setup lang="ts">
import type { ClauseView } from '@/api/types'

defineProps<{
  clauses: ClauseView[]
  status: string
  retrying?: boolean
}>()

const emit = defineEmits<{ (e: 'retry'): void }>()
</script>

<template>
  <div>
    <el-alert
      v-if="status === 'degraded'"
      type="warning"
      :closable="false"
      show-icon
      title="法规依据暂缺（检索异常）"
    >
      <div class="alert-row">
        <span>可单独重试法规检索，不影响已完成的识别与分级结果。</span>
        <el-button size="small" type="warning" plain :loading="retrying" @click="emit('retry')">
          重新检索
        </el-button>
      </div>
    </el-alert>

    <el-alert
      v-else-if="status === 'miss' || !clauses.length"
      type="info"
      :closable="false"
      show-icon
      title="未匹配到直接条款，建议人工核实"
    />

    <div v-else class="clause-list">
      <div v-for="clause in clauses" :key="clause.clause_no" class="clause-card">
        <div class="head">
          <span class="no">{{ clause.clause_no }}</span>
          <span class="law">{{ clause.law_name }}</span>
          <el-tag v-if="clause.match_note" size="small" type="info">{{ clause.match_note }}</el-tag>
          <span class="score">匹配度 {{ (clause.score * 100).toFixed(0) }}%</span>
        </div>
        <p class="text">{{ clause.text }}</p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.clause-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.clause-card {
  border: 1px solid #e3e8ee;
  border-left: 3px solid #2f7f9e;
  border-radius: 8px;
  padding: 12px 14px;
  background: #fbfdfe;
}
.head {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.no {
  font-weight: 700;
  color: #1c4a63;
}
.law {
  font-size: 12px;
  color: #52606d;
}
.score {
  margin-left: auto;
  font-size: 12px;
  color: #8a96a3;
}
.text {
  margin: 8px 0 0;
  font-size: 13.5px;
  line-height: 1.75;
  color: #1f2933;
}
.alert-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 4px;
  font-size: 12.5px;
}
</style>