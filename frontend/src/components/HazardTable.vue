<script setup lang="ts">
import { computed } from 'vue'
import type { HazardView } from '@/api/types'

const props = withDefaults(
  defineProps<{
    hazards: HazardView[]
    suspects: HazardView[]
    thresholdHigh?: number
    thresholdMid?: number
  }>(),
  { thresholdHigh: 0.7, thresholdMid: 0.4 },
)

interface Group {
  seq: number
  items: HazardView[]
}

/** 按来源照片分组，便于网格员对照"第几张照片"复核 */
const groups = computed<Group[]>(() => {
  const map = new Map<number, HazardView[]>()
  props.hazards.forEach((item) => {
    const seq = item.photo_seq || 1
    map.set(seq, [...(map.get(seq) || []), item])
  })
  return Array.from(map.entries())
    .sort((a, b) => a[0] - b[0])
    .map(([seq, items]) => ({
      seq,
      items: [...items].sort((a, b) => b.confidence - a.confidence),
    }))
})

function confidenceTag(value: number): 'success' | 'warning' | 'danger' {
  if (value >= props.thresholdHigh) return 'danger'
  if (value >= props.thresholdMid) return 'warning'
  return 'success'
}

</script>

<template>
  <div>
    <div v-if="!hazards.length && !suspects.length" class="empty">
      本次巡护未发现明显隐患
    </div>

    <div v-for="group in groups" :key="group.seq" class="group">
      <div class="group-title">第 {{ group.seq }} 张照片</div>
      <el-table :data="group.items" size="small" border>
        <el-table-column prop="category" label="隐患类别" width="150" />
        <el-table-column label="置信度" width="110">
          <template #default="{ row }">
            <el-tag :type="confidenceTag(row.confidence)" size="small">
              {{ row.confidence.toFixed(2) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="target_count" label="数量" width="80" />
        <el-table-column prop="position_desc" label="位置描述" min-width="140" />
        <el-table-column prop="hazard_status" label="判定" width="100" />
      </el-table>
    </div>

    <div v-if="suspects.length" class="suspect-block">
      <div class="suspect-title">
        疑似隐患（不计入风险分级）
        <el-tooltip content="置信度低于阈值，仅作提示，需人工现场复核" placement="top">
          <span class="hint">?</span>
        </el-tooltip>
      </div>
      <el-table :data="suspects" size="small" border>
        <el-table-column prop="category" label="类别" width="150" />
        <el-table-column label="置信度" width="110">
          <template #default="{ row }">{{ row.confidence.toFixed(2) }}</template>
        </el-table-column>
        <el-table-column prop="photo_seq" label="来源照片" width="100" />
        <el-table-column prop="position_desc" label="位置描述" min-width="140" />
      </el-table>
    </div>
  </div>
</template>

<style scoped>
.empty {
  padding: 26px;
  text-align: center;
  color: #8a96a3;
  background: #f7fafc;
  border-radius: 10px;
}
.group + .group {
  margin-top: 14px;
}
.group-title {
  font-size: 13px;
  color: #2f7f9e;
  font-weight: 600;
  margin-bottom: 8px;
}
.suspect-block {
  margin-top: 18px;
  padding-top: 14px;
  border-top: 1px dashed #e3e8ee;
}
.suspect-title {
  font-size: 13px;
  color: #b9770e;
  font-weight: 600;
  margin-bottom: 8px;
}
.hint {
  display: inline-flex;
  width: 15px;
  height: 15px;
  border-radius: 50%;
  border: 1px solid #d8b26a;
  align-items: center;
  justify-content: center;
  font-size: 11px;
  margin-left: 4px;
}
</style>