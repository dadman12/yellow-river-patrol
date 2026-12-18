<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useSyncStore } from '@/stores/sync'
import { ElMessage, ElMessageBox } from 'element-plus'
import { archiveLedger, deletePatrol, ledgerDownloadUrl, listPatrols } from '@/api/patrolApi'
import type { PatrolSummary } from '@/api/types'
import RiskBadge from '@/components/RiskBadge.vue'
import RiskDonut from '@/components/RiskDonut.vue'

const router = useRouter()
const route = useRoute()

const loading = ref(false)
const archiving = ref(false)
const deleting = ref(false)
const selectingAll = ref(false)
const selectedRows = ref<PatrolSummary[]>([])
const items = ref<PatrolSummary[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(10)
// 支持从工作台预警铃铛带 ?risk=高 跳转
const riskLevel = ref(String(route.query.risk || ''))
const hasHazard = ref(route.query.hazard === '1')
const keyword = ref('')
const errorText = ref('')

const RISK_OPTIONS = ['高', '中', '低', '无']

const pageHighCount = computed(
  () => items.value.filter((item) => item.risk_level === '高').length,
)
const pageHazardCount = computed(
  () => items.value.filter((item) => (item.hazard_categories || []).length > 0).length,
)
const pageLocationCount = computed(
  () => new Set(items.value.map((item) => item.location)).size,
)
const pageRiskCounts = computed<Record<string, number>>(() => {
  const counts: Record<string, number> = { 高: 0, 中: 0, 低: 0, 无: 0 }
  for (const item of items.value) {
    const level = item.risk_level || '无'
    counts[level] = (counts[level] || 0) + 1
  }
return counts
})

// 收到移动端上报/处理完成事件后自动刷新当前页
const sync = useSyncStore()
let syncTimer = 0
watch(
  () => sync.version,
  () => {
    window.clearTimeout(syncTimer)
    syncTimer = window.setTimeout(() => load(), 900)
  },
)
onBeforeUnmount(() => window.clearTimeout(syncTimer))


async function load(): Promise<void> {
  loading.value = true
  errorText.value = ''
  try {
    const data = await listPatrols({
      risk_level: riskLevel.value || undefined,
      location_keyword: keyword.value.trim() || undefined,
      has_hazard: hasHazard.value || undefined,
      page: page.value,
      page_size: pageSize.value,
    })
    items.value = data.items
    total.value = data.total
    selectedRows.value = []
  } catch (error) {
    errorText.value = error instanceof Error ? error.message : '查询失败，请重试'
  } finally {
    loading.value = false
  }
}

function search(): void {
  page.value = 1
  load()
}

function clearFilters(): void {
  riskLevel.value = ''
  keyword.value = ''
  hasHazard.value = false
  page.value = 1
  load()
}

/** 批量导出到 Excel 台账：有选中用选中，未选中则导出当前页。 */
async function batchArchive(): Promise<void> {
  const rows = selectedRows.value.length ? selectedRows.value : items.value
  if (!rows.length) {
    ElMessage.warning('没有可导出的记录')
    return
  }

  try {
    await ElMessageBox.confirm(
      `将 ${rows.length} 条记录写入 Excel 台账，是否继续？`,
      '导出 Excel 台账',
      { type: 'warning', confirmButtonText: '开始导出', cancelButtonText: '取消' },
    )
  } catch {
    return
  }

  archiving.value = true
  let success = 0
  let failed = 0
  for (const row of rows) {
    try {
      await archiveLedger(row.record_id)
      success += 1
    } catch {
      failed += 1
    }
  }
  archiving.value = false

  if (success > 0) {
    // 写完直接下载台账文件，不提示存放路径
    const link = document.createElement('a')
    link.href = ledgerDownloadUrl()
    link.download = ''
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    ElMessage.success(
      `已导出 Excel 台账：成功 ${success} 条${failed ? `，失败 ${failed} 条` : ''}`,
    )
  } else {
    ElMessage.error(`导出失败（${failed} 条），请确认记录已处理完成`)
  }
}

const allSelected = computed(
  () => total.value > 0 && selectedRows.value.length >= total.value,
)

/** 全选全部记录（跨分页，沿用当前筛选条件）。 */
async function toggleAll(): Promise<void> {
  if (allSelected.value) {
    selectedRows.value = []
    return
  }

  selectingAll.value = true
  try {
    const collected: PatrolSummary[] = []
    let current = 1
    while (collected.length < total.value && current <= 40) {
      const data = await listPatrols({
        risk_level: riskLevel.value || undefined,
        location_keyword: keyword.value.trim() || undefined,
        has_hazard: hasHazard.value || undefined,
        page: current,
        page_size: 50,
      })
      collected.push(...data.items)
      if (data.items.length < 50) break
      current += 1
    }
    selectedRows.value = collected
    ElMessage.success(`已全选 ${collected.length} 条记录`)
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '全选失败，请重试')
  } finally {
    selectingAll.value = false
  }
}

  function toggleRow(row: PatrolSummary): void {
  const index = selectedRows.value.findIndex((item) => item.record_id === row.record_id)
  if (index >= 0) {
    selectedRows.value.splice(index, 1)
  } else {
    selectedRows.value.push(row)
  }
}


function rowClass({ row }: { row: PatrolSummary }): string {
  return selectedRows.value.some((item) => item.record_id === row.record_id)
    ? 'is-selected-row'
    : ''
}

async function removeRecord(row: PatrolSummary): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确定删除「${row.location}」的巡护记录？照片、视频、工单和台账行会一并删除，且不可恢复。`,
      '删除记录',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }

  deleting.value = true
  try {
    await deletePatrol(row.record_id)
    ElMessage.success('巡护记录已删除')
    await load()
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '删除失败，请重试')
  } finally {
    deleting.value = false
  }
}

async function batchDelete(): Promise<void> {
  if (!selectedRows.value.length) {
    ElMessage.warning('请先勾选要删除的记录')
    return
  }

  try {
    await ElMessageBox.confirm(
      `确定删除选中的 ${selectedRows.value.length} 条记录？照片、视频、工单和台账行会一并删除，且不可恢复。`,
      '删除记录',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }

  deleting.value = true
  let success = 0
  let failed = 0
  for (const row of selectedRows.value) {
    try {
      await deletePatrol(row.record_id)
      success += 1
    } catch {
      failed += 1
    }
  }
  deleting.value = false
  selectedRows.value = []

  if (success > 0) {
    ElMessage.success(`已删除 ${success} 条${failed ? `，失败 ${failed} 条` : ''}`)
  } else {
    ElMessage.error(`删除失败（${failed} 条）`)
  }
  await load()
}

onMounted(load)
</script>

<template>
  <div>
    <div class="list-head">
      <div>
        <h2 class="page-title">记录台账</h2>
        <p class="page-subtitle">
          按巡护时间倒序展示历史记录，支持风险等级与点位关键字筛选。
        </p>
      </div>
      <div class="head-actions">
        <el-button type="warning" plain :loading="archiving" @click="batchArchive">
          导出 Excel 台账
        </el-button>
        <el-button plain :loading="selectingAll" @click="toggleAll">
          {{ allSelected ? '取消全选' : '全选全部' }}
        </el-button>
        <el-button
          type="danger"
          plain
          :disabled="!selectedRows.length"
          :loading="deleting"
          @click="batchDelete"
        >
          删除
        </el-button>
        <el-button type="success" plain @click="router.push('/submit')">新建巡护</el-button>
      </div>
    </div>

    <!-- 筛选条件放在标题操作栏下方 -->
    <div class="card">
      <div class="filters">
        <el-select v-model="riskLevel" placeholder="风险等级" clearable style="width: 140px" @change="search">
          <el-option v-for="level in RISK_OPTIONS" :key="level" :label="`${level}风险`" :value="level" />
        </el-select>
        <el-input
          v-model="keyword"
          placeholder="点位关键字，如：渠口"
          maxlength="50"
          clearable
          style="width: 240px"
          @keyup.enter="search"
        />
        <el-checkbox v-model="hasHazard" @change="search">仅看含隐患</el-checkbox>
        <el-button type="primary" @click="search">查询</el-button>
        <el-button @click="clearFilters">清空筛选</el-button>
      </div>
    </div>

    <!-- 当前页统计 -->
    <div class="summary-grid">
      <div class="summary-card">
        <span class="summary-num">{{ total }}</span>
        <span class="summary-label">台账总数</span>
      </div>
      <div class="summary-card">
        <span class="summary-num is-danger">{{ pageHighCount }}</span>
        <span class="summary-label">当前页高风险</span>
      </div>
      <div class="summary-card">
        <span class="summary-num is-warning">{{ pageHazardCount }}</span>
        <span class="summary-label">当前页含隐患</span>
      </div>
      <div class="summary-card">
        <span class="summary-num is-primary">{{ pageLocationCount }}</span>
        <span class="summary-label">当前页点位</span>
      </div>
    </div>

    <!-- 风险分布 -->
    <div class="card overview-card">
      <div class="overview-head">
        <div class="section-title">当前页风险分布</div>
        <span class="overview-note">
          统计范围：当前页 {{ items.length }} 条记录，全量 {{ total }} 条
        </span>
      </div>
      <RiskDonut :counts="pageRiskCounts" />
    </div>

    <div class="card">

      <el-alert v-if="errorText" type="error" :title="errorText" :closable="false" show-icon />

      <el-table
        v-loading="loading"
        :data="items"
        border
        stripe
        :row-class-name="rowClass"
        @row-click="toggleRow"
      >
        <el-table-column prop="work_order_no" label="工单编号" width="170">
          <template #default="{ row }">{{ row.work_order_no || '—' }}</template>
        </el-table-column>
        <el-table-column prop="patrol_time" label="巡护时间" width="150" />
        <el-table-column prop="inspector" label="巡护人" width="110" />
        <el-table-column prop="location" label="巡护点位" min-width="220" show-overflow-tooltip />
        <el-table-column label="隐患类别" min-width="160">
          <template #default="{ row }">
            {{ row.hazard_categories?.length ? row.hazard_categories.join('、') : '无' }}
          </template>
        </el-table-column>
        <el-table-column label="风险等级" width="110">
          <template #default="{ row }">
            <RiskBadge :level="row.risk_level" size="small" />
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="100" />
        <el-table-column label="操作" width="160" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click.stop="router.push(`/records/${row.record_id}`)">查看</el-button>
            <el-button link type="danger" :disabled="deleting" @click.stop="removeRecord(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>

      <el-empty
        v-if="!loading && !items.length"
        description="未查询到符合条件的记录"
      >
        <el-button @click="clearFilters">清空筛选</el-button>
      </el-empty>

      <div class="pager">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next"
          @current-change="load"
          @size-change="load"
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
.list-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}

.head-actions {
  display: flex;
  gap: 10px;
}

.summary-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.summary-card {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 14px 16px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: #fff;
  box-shadow: 0 6px 18px rgba(15, 44, 63, 0.04);
}

.summary-num {
  font-size: 24px;
  font-weight: 700;
  line-height: 1.2;
  color: var(--ink-900);
  font-family: 'DIN Alternate', 'Segoe UI', sans-serif;
}

.summary-num.is-danger {
  color: var(--danger);
}

.summary-num.is-warning {
  color: var(--warning);
}

.summary-num.is-primary {
  color: var(--river-700);
}

.summary-label {
  font-size: 12px;
  color: var(--ink-600);
}

.overview-card {
  margin-bottom: 16px;
}

.overview-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.overview-note {
  font-size: 11px;
  color: var(--ink-400);
}

.filters {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

:deep(.el-table .is-selected-row > td) {
  background: #eef4f5 !important;
}

.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 14px;
}

@media (max-width: 900px) {
  .summary-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 560px) {
  .summary-grid {
    grid-template-columns: 1fr;
  }

  .head-actions {
    width: 100%;
  }
}
</style>