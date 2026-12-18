<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { deletePatrol, listPatrols, wordDownloadUrl } from '@/api/patrolApi'
import type { PatrolSummary } from '@/api/types'
import RiskBadge from '@/components/RiskBadge.vue'

const router = useRouter()
const loading = ref(true)
const errorText = ref('')
const items = ref<PatrolSummary[]>([])
const total = ref(0)
const deletingId = ref('')

async function load(): Promise<void> {
  loading.value = true
  errorText.value = ''
  try {
    const data = await listPatrols({ page: 1, page_size: 20 })
    items.value = data.items
    total.value = data.total
  } catch (error) {
    errorText.value = error instanceof Error ? error.message : '记录加载失败'
  } finally {
    loading.value = false
  }
}

onMounted(load)

/** 删除一条记录，删除后同步更新列表与总数。 */
async function removeRecord(item: PatrolSummary): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确定删除「${item.location}」这条记录？照片、工单和台账行会一并删除，且不可恢复。`,
      '删除记录',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }

  deletingId.value = item.record_id
  try {
    await deletePatrol(item.record_id)
    items.value = items.value.filter((row) => row.record_id !== item.record_id)
    total.value = Math.max(0, total.value - 1)
    ElMessage.success('已删除该记录')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '删除失败，请重试')
  } finally {
    deletingId.value = ''
  }
}

/** 导出该记录的 Word 工单。 */
function downloadWord(item: PatrolSummary): void {
  if (item.status !== '已完成') {
    ElMessage.warning('该记录还在处理中，工单生成后才能导出')
    return
  }
  const link = document.createElement('a')
  link.href = wordDownloadUrl(item.record_id)
  link.download = ''
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  ElMessage.success('正在导出 Word 工单')
}
</script>

<template>
  <div class="mobile-records">
    <div class="records-head">
      <div>
        <h2 class="mobile-title">巡护记录</h2>
        <p class="mobile-sub">共 {{ total }} 条，点击查看详情</p>
      </div>
      <el-button size="small" :loading="loading" @click="load">刷新</el-button>
    </div>

    <el-alert v-if="errorText" type="error" :title="errorText" :closable="false" show-icon />

    <div v-loading="loading" class="record-list">
      <article
        v-for="item in items"
        :key="item.record_id"
        class="record-card"
        @click="router.push(`/m/result/${item.record_id}`)"
      >
        <div class="record-top">
          <span class="record-location">{{ item.location }}</span>
          <RiskBadge :level="item.risk_level" size="small" />
        </div>
        <div class="record-meta">
          {{ item.patrol_time }}　·　{{ item.inspector }}　·　{{ item.status }}
        </div>
        <div class="record-hazards">
          {{ item.hazard_categories?.length ? item.hazard_categories.join('、') : '未发现明显隐患' }}
        </div>
        <div class="record-foot">
          <span>{{ item.work_order_no || item.record_id }}</span>
          <div class="record-actions">
            <span class="record-link">查看 ›</span>
            <el-button size="small" type="primary" text @click.stop="downloadWord(item)">
              导出 Word
            </el-button>
            <el-button
              size="small"
              type="danger"
              text
              :loading="deletingId === item.record_id"
              @click.stop="removeRecord(item)"
            >
              删除
            </el-button>
          </div>
        </div>
      </article>

      <el-empty v-if="!loading && !items.length" description="暂无巡护记录" />
    </div>
  </div>
</template>

<style scoped>
.mobile-records {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.records-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.mobile-title {
  margin: 0;
  font-family: 'Songti SC', 'SimSun', serif;
  font-size: 20px;
  letter-spacing: 1px;
  color: var(--river-900);
}

.mobile-sub {
  margin: 4px 0 0;
  font-size: 11px;
  color: var(--ink-400);
}

.record-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-height: 120px;
}

.record-card {
  padding: 13px 14px;
  border: 1px solid var(--line);
  border-left: 3px solid var(--gold-500);
  border-radius: 8px;
  background: #fffdf9;
  box-shadow: 0 6px 16px rgba(74, 66, 56, 0.05);
  cursor: pointer;
}

.record-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.record-location {
  font-size: 14px;
  font-weight: 600;
  color: var(--ink-900);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.record-meta {
  margin-top: 5px;
  font-size: 11px;
  color: var(--ink-400);
}

.record-hazards {
  margin-top: 7px;
  padding: 5px 8px;
  border-radius: 5px;
  background: #faf4e8;
  font-size: 12px;
  color: var(--ink-700);
}

.record-foot {
  display: flex;
  justify-content: space-between;
  margin-top: 8px;
  font-size: 11px;
  color: var(--ink-400);
  font-family: 'Consolas', monospace;
}

.record-link {
  color: var(--gold-700);
}

.record-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
</style>