<script setup lang="ts">
import { computed } from 'vue'
import type { PatrolDetail } from '@/api/types'
import RiskBadge from './RiskBadge.vue'

const props = defineProps<{ detail: PatrolDetail }>()

// 八要素：由系统确定性装配，任一缺失以固定说明占位（DC-5-2）
const eight = computed(() => {
  const workOrder = props.detail.work_order
  return [
    { label: '工单编号', value: workOrder?.work_order_no || '—' },
    { label: '巡护人', value: props.detail.patrol.inspector || '—' },
    { label: '巡护点位', value: props.detail.patrol.location || '—' },
    { label: '巡护时间', value: props.detail.patrol.patrol_time || '—' },
    { label: '隐患清单', value: `${props.detail.hazards.length} 项` },
    {
      label: '风险等级',
      value: props.detail.risk?.effective_level || '—',
      badge: true,
    },
    {
      label: '法规依据',
      value:
        props.detail.clause_status === 'hit'
          ? props.detail.clauses.map((item) => item.clause_no).join('、')
          : props.detail.clause_status === 'degraded'
            ? '法规依据暂缺（检索异常）'
            : '未匹配到直接条款',
    },
    { label: '整改建议', value: `${props.detail.suggestions.length} 条` },
  ]
})
</script>

<template>
  <div>
    <div class="eight-grid">
      <div v-for="item in eight" :key="item.label" class="eight-item">
        <div class="label">{{ item.label }}</div>
        <div class="value">
          <RiskBadge v-if="item.badge" :level="detail.risk?.effective_level" size="small" />
          <span v-else>{{ item.value }}</span>
        </div>
      </div>
    </div>

    <div class="block">
      <div class="block-title">一、隐患清单</div>
      <el-table :data="detail.hazards" size="small" border>
        <el-table-column prop="category" label="隐患类别" width="150" />
        <el-table-column label="来源照片" width="100">
          <template #default="{ row }">第 {{ row.photo_seq }} 张</template>
        </el-table-column>
        <el-table-column label="置信度" width="90">
          <template #default="{ row }">{{ row.confidence.toFixed(2) }}</template>
        </el-table-column>
        <el-table-column prop="position_desc" label="位置描述" min-width="140" />
        <el-table-column prop="target_count" label="数量" width="80" />
      </el-table>
    </div>

    <div class="block">
      <div class="block-title">二、风险判定与触发规则</div>
      <p class="rule-text">{{ detail.risk?.rule_text || '—' }}</p>
      <div v-if="detail.risk?.manual_adjust" class="adjust">
        人工调整：{{ detail.risk.manual_adjust.operator }}　
        {{ detail.risk.manual_adjust.reason }}
        <span class="muted">（系统原判定 {{ detail.risk.system_level }} 保持不变）</span>
      </div>
    </div>

    <div class="block">
      <div class="block-title">三、法规依据</div>
      <div v-for="clause in detail.clauses" :key="clause.clause_no" class="clause">
        <strong>{{ clause.law_name }} {{ clause.clause_no }}</strong>
        <p>{{ clause.text }}</p>
      </div>
      <p v-if="!detail.clauses.length" class="muted">未匹配到直接条款，建议人工核实。</p>
    </div>

    <div class="block">
      <div class="block-title">四、整改建议</div>
      <ol class="suggestions">
        <li v-for="(item, index) in detail.suggestions" :key="index">
          {{ item.text }}
          <span v-if="item.responsible" class="muted">
            （责任主体：{{ item.responsible }}；时限：{{ item.deadline }}）
          </span>
        </li>
      </ol>
      <p v-if="!detail.suggestions.length" class="muted">本次巡护未发现明显隐患，无需整改建议。</p>
    </div>
  </div>
</template>

<style scoped>
.eight-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 20px;
}
@media (max-width: 820px) {
  .eight-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
.eight-item {
  background: #f7fafc;
  border: 1px solid #e8eef3;
  border-radius: 8px;
  padding: 10px 12px;
}
.label {
  font-size: 11px;
  color: #8a96a3;
  margin-bottom: 4px;
}
.value {
  font-size: 13.5px;
  font-weight: 600;
  color: #1f2933;
  word-break: break-all;
}
.block {
  margin-top: 16px;
}
.block-title {
  font-size: 13px;
  font-weight: 600;
  color: #1c4a63;
  margin-bottom: 8px;
}
.rule-text {
  margin: 0;
  font-size: 13px;
  line-height: 1.7;
  color: #1f2933;
}
.adjust {
  margin-top: 8px;
  font-size: 12.5px;
  color: #b9770e;
  background: #fef9ef;
  border-radius: 6px;
  padding: 8px 10px;
}
.clause p {
  margin: 4px 0 10px;
  font-size: 13px;
  line-height: 1.7;
  color: #52606d;
}
.suggestions {
  margin: 0;
  padding-left: 20px;
  font-size: 13px;
  line-height: 1.9;
  color: #1f2933;
}
</style>