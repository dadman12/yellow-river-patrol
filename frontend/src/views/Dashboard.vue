<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { listPatrols } from '@/api/patrolApi'
import { useSyncStore } from '@/stores/sync'
import type { PatrolSummary } from '@/api/types'
import StatCard from '@/components/StatCard.vue'
import RiskDonut from '@/components/RiskDonut.vue'
import TrendBars from '@/components/TrendBars.vue'
import CategoryRank from '@/components/CategoryRank.vue'
import RiverMap from '@/components/RiverMap.vue'
import RiskBadge from '@/components/RiskBadge.vue'

const router = useRouter()

const loading = ref(true)
const errorText = ref('')
const records = ref<PatrolSummary[]>([])
const total = ref(0)

/** 分页拉取全部记录：单页上限 50，最多拉取 6 页，演示数据足够。 */
async function loadAll(): Promise<void> {
  loading.value = true
  errorText.value = ''
  try {
    const first = await listPatrols({ page: 1, page_size: 50 })
    const all = [...first.items]
    const pages = Math.min(Math.ceil(first.total / 50), 6)
    for (let page = 2; page <= pages; page += 1) {
      const next = await listPatrols({ page, page_size: 50 })
      all.push(...next.items)
    }
    records.value = all
    total.value = first.total
  } catch (error) {
    errorText.value = error instanceof Error ? error.message : '工作台数据加载失败'
  } finally {
    loading.value = false
  }
}

onMounted(loadAll)

// 收到全局事件（移动端上报/处理完成）后自动刷新工作台
const sync = useSyncStore()
let syncTimer = 0
watch(
  () => sync.version,
  () => {
    window.clearTimeout(syncTimer)
    syncTimer = window.setTimeout(() => loadAll(), 800)
  },
)
onBeforeUnmount(() => window.clearTimeout(syncTimer))

const hazardRecordCount = computed(
  () => records.value.filter((item) => (item.hazard_categories || []).length > 0).length,
)

const highRiskCount = computed(
  () => records.value.filter((item) => item.risk_level === '高').length,
)

const coveredLocations = computed(() => {
  const names = records.value
    .map((item) => (item.location || '').split('/')[0].trim())
    .filter(Boolean)
  return new Set(names).size
})

const riskCounts = computed<Record<string, number>>(() => {
  const counts: Record<string, number> = { 高: 0, 中: 0, 低: 0, 无: 0 }
  for (const item of records.value) {
    const level = item.risk_level || '无'
    counts[level] = (counts[level] || 0) + 1
  }
  return counts
})

function dateKey(date: Date): string {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

const trendItems = computed(() => {
  const today = new Date()
  const days = Array.from({ length: 7 }, (_, index) => {
    const date = new Date(today)
    date.setDate(today.getDate() - (6 - index))
    const key = dateKey(date)
    return { key, label: key.slice(5), patrol: 0, hazard: 0 }
  })
  const mapping = new Map(days.map((item) => [item.key, item]))

  for (const record of records.value) {
    const key = (record.patrol_time || '').slice(0, 10)
    const bucket = mapping.get(key)
    if (!bucket) continue
    bucket.patrol += 1
    bucket.hazard += (record.hazard_categories || []).length
  }
  return days
})

const categoryItems = computed(() => {
  const counter = new Map<string, number>()
  for (const record of records.value) {
    for (const name of record.hazard_categories || []) {
      counter.set(name, (counter.get(name) || 0) + 1)
    }
  }
  return Array.from(counter.entries())
    .map(([name, count]) => ({ name, count }))
    .sort((a, b) => b.count - a.count)
    .slice(0, 6)
})

const recentItems = computed(() => records.value.slice(0, 8))
const alertItems = computed(() =>
  records.value.filter((item) => item.risk_level === '高').slice(0, 5),
)

const mapPoints = computed(() =>
  records.value.slice(0, 40).map((item) => ({
    id: item.record_id,
    location: item.location,
    risk: item.risk_level || '无',
    time: item.patrol_time,
  })),
)

const todayText = computed(() => {
  const now = new Date()
  return `${now.getFullYear()} 年 ${now.getMonth() + 1} 月 ${now.getDate()} 日`
})

function openRecord(recordId: string): void {
  router.push(`/records/${recordId}`)
}
</script>

<template>
  <div class="dashboard">
    <div class="dash-head">
      <div>
        <div class="dash-eyebrow">贺兰山下 · 黄河岸边 · 塞上江南</div>
        <h2 class="page-title">黄河巡护态势</h2>
        <p class="page-subtitle">
          宁夏沿黄生态网格巡护总览　·　{{ todayText }}　·　数据来自本机巡护台账
        </p>
      </div>
      <div class="head-actions">
        <el-button type="primary" @click="router.push('/submit')">新建巡护</el-button>
        <el-button @click="router.push('/records')">查看全部台账</el-button>
      </div>
    </div>

    <el-alert
      v-if="errorText"
      type="error"
      :title="errorText"
      :closable="false"
      show-icon
      class="dash-alert"
    />

    <div v-loading="loading" class="stat-grid">
      <StatCard
        label="累计巡护记录"
        :value="total"
        mark="巡"
        tone="primary"
        hint="本机累计受理条数，点击查看台账"
        @click="router.push('/records')"
      />
      <StatCard
        label="发现隐患记录"
        :value="hazardRecordCount"
        mark="患"
        tone="warning"
        hint="至少识别到一类隐患，点击筛选"
        @click="router.push('/records?hazard=1')"
      />
      <StatCard
        label="高风险记录"
        :value="highRiskCount"
        mark="险"
        tone="danger"
        hint="需立即上报处置，点击筛选"
        @click="router.push('/records?risk=高')"
      />
      <StatCard
        label="覆盖点位"
        :value="coveredLocations"
        mark="点"
        tone="success"
        hint="按县区/河段去重，点击查看台账"
        @click="router.push('/records')"
      />
    </div>

    <div class="dash-row">
      <div class="card panel">
        <div class="section-title">近 7 日巡护与隐患趋势</div>
        <TrendBars :items="trendItems" />
      </div>
      <div class="card panel">
        <div class="section-title">风险等级分布</div>
        <RiskDonut :counts="riskCounts" />
      </div>
    </div>

    <div class="dash-row">
      <div class="card panel">
        <div class="section-title">宁夏黄河巡护点位示意</div>
        <RiverMap :points="mapPoints" @select="openRecord" />
      </div>
      <div class="card panel">
        <div class="section-title">隐患类别排行</div>
        <CategoryRank :items="categoryItems" />
      </div>
    </div>

    <div class="dash-row">
      <div class="card panel">
        <div class="section-title">最近巡护记录</div>
        <el-table :data="recentItems" size="small" border stripe class="recent-table">
          <el-table-column prop="work_order_no" label="工单编号" width="156">
            <template #default="{ row }">{{ row.work_order_no || '—' }}</template>
          </el-table-column>
          <el-table-column prop="patrol_time" label="巡护时间" width="140" />
          <el-table-column prop="location" label="巡护点位" min-width="170" show-overflow-tooltip />
          <el-table-column label="风险等级" width="96">
            <template #default="{ row }">
              <RiskBadge :level="row.risk_level" size="small" />
            </template>
          </el-table-column>
          <el-table-column label="操作" width="70" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" @click="router.push(`/records/${row.record_id}`)">
                查看
              </el-button>
            </template>
          </el-table-column>
        </el-table>
        <el-empty
          v-if="!loading && !recentItems.length"
          description="暂无巡护记录，先完成一次巡护上报"
          :image-size="64"
        >
          <el-button type="primary" @click="router.push('/submit')">去上报</el-button>
        </el-empty>
      </div>

      <div class="card panel">
        <div class="section-title">高风险预警</div>
        <div v-if="alertItems.length" class="alert-list">
          <div
            v-for="item in alertItems"
            :key="item.record_id"
            class="alert-item"
            @click="router.push(`/records/${item.record_id}`)"
          >
            <div class="alert-top">
              <span class="alert-location">{{ item.location }}</span>
              <RiskBadge :level="item.risk_level" size="small" />
            </div>
            <div class="alert-meta">
              {{ item.patrol_time }}　·　{{ item.inspector }}　·　{{ (item.hazard_categories || []).join('、') || '未标注隐患' }}
            </div>
          </div>
        </div>
        <el-empty v-else description="暂无高风险预警" :image-size="60" />
      </div>
    </div>
  </div>
</template>

<style scoped>
.dashboard {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.dash-eyebrow {
  margin-bottom: 6px;
  font-family: 'KaiTi', 'STKaiti', serif;
  font-size: 12px;
  letter-spacing: 3px;
  color: var(--gold-700);
}

.dash-head {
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

.dash-alert {
  margin-bottom: 2px;
}

.stat-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
}

.dash-row {
  display: grid;
  grid-template-columns: 1.65fr 1fr;
  gap: 16px;
}

.panel {
  min-width: 0;
}

.recent-table {
  width: 100%;
}

.alert-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.alert-item {
  padding: 10px 12px;
  border: 1px solid #f3d6d2;
  border-left: 3px solid var(--danger);
  border-radius: 8px;
  background: #fdf7f6;
  cursor: pointer;
  transition: background 0.2s ease;
}

.alert-item:hover {
  background: #fbeceb;
}

.alert-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.alert-location {
  font-size: 13px;
  font-weight: 600;
  color: var(--ink-900);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.alert-meta {
  margin-top: 5px;
  font-size: 11px;
  color: var(--ink-400);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

@media (max-width: 1040px) {
  .stat-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .dash-row {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 560px) {
  .stat-grid {
    grid-template-columns: 1fr;
  }

  .head-actions {
    width: 100%;
  }
}
</style>