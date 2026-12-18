<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { getPatrol } from '@/api/patrolApi'
import type { PatrolDetail } from '@/api/types'
import RiskBadge from '@/components/RiskBadge.vue'
import PhotoGallery from '@/components/PhotoGallery.vue'
import VideoPanel from '@/components/VideoPanel.vue'
import HazardTable from '@/components/HazardTable.vue'
import ClausePanel from '@/components/ClausePanel.vue'
import WorkOrderPreview from '@/components/WorkOrderPreview.vue'
import BriefingPanel from '@/components/BriefingPanel.vue'
import ExportActions from '@/components/ExportActions.vue'
import ChatPanel from '@/components/ChatPanel.vue'

const route = useRoute()
const router = useRouter()
const recordId = String(route.params.id)

const detail = ref<PatrolDetail | null>(null)
const loading = ref(true)

async function load() {
  loading.value = true
  try {
    detail.value = await getPatrol(recordId)
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '加载失败，请重试')
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <div v-if="detail">
    <div class="head-row">
      <div>
        <h2 class="page-title">
          巡护记录详情
          <RiskBadge :level="detail.risk?.effective_level" size="large" />
        </h2>
        <p class="page-subtitle">
          {{ detail.patrol.inspector }}　·　{{ detail.patrol.patrol_time }}　·　{{ detail.patrol.location }}
        </p>
      </div>
      <div class="head-actions">
        <el-tag effect="plain">{{ detail.status }}</el-tag>
        <el-button size="small" @click="router.push(`/result/${recordId}`)">进入结果页</el-button>
        <el-button size="small" @click="router.push('/records')">返回列表</el-button>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="section-title">现场照片与标注</div>
        <PhotoGallery :photos="detail.photos" />
      </div>
      <div class="card">
        <div class="section-title">巡护信息</div>
        <el-descriptions :column="1" border size="small">
          <el-descriptions-item label="工单编号">
            {{ detail.work_order?.work_order_no || '—' }}
          </el-descriptions-item>
          <el-descriptions-item label="巡护人">{{ detail.patrol.inspector }}</el-descriptions-item>
          <el-descriptions-item label="巡护点位">{{ detail.patrol.location }}</el-descriptions-item>
          <el-descriptions-item label="巡护时间">{{ detail.patrol.patrol_time }}</el-descriptions-item>
          <el-descriptions-item label="巡护备注">{{ detail.patrol.remark || '（未填写）' }}</el-descriptions-item>
          <el-descriptions-item label="法规检索状态">{{ detail.clause_status }}</el-descriptions-item>
          <el-descriptions-item label="导出状态">{{ detail.export_status }}</el-descriptions-item>
        </el-descriptions>
      </div>
    </div>

    <div v-if="detail.videos?.length" class="card">
      <div class="section-title">现场视频与研判</div>
      <VideoPanel :record-id="recordId" :videos="detail.videos" @analyzed="load" />
    </div>

    <div class="card">
      <div class="section-title">隐患清单</div>
      <HazardTable :hazards="detail.hazards" :suspects="detail.suspects" />
    </div>

    <div class="card">
      <div class="section-title">风险判定</div>
      <p class="rule">{{ detail.risk?.rule_text || '—' }}</p>
      <p v-if="detail.risk?.manual_adjust" class="manual">
        人工调整：{{ detail.risk.manual_adjust.operator }} — {{ detail.risk.manual_adjust.reason }}
      </p>
    </div>

    <div class="card">
      <div class="section-title">法规依据</div>
      <ClausePanel :clauses="detail.clauses" :status="detail.clause_status" />
    </div>

    <div class="card">
      <div class="section-title">巡护工单</div>
      <WorkOrderPreview :detail="detail" />
    </div>

    <div class="card">
      <div class="section-title">上报简报</div>
      <BriefingPanel :briefing="detail.briefing" />
    </div>

    <div class="card">
      <div class="section-title">导出与归档</div>
      <ExportActions
        :record-id="recordId"
        :ready="!!detail.work_order"
        :export-status="detail.export_status"
        :has-degradation="detail.degradations.length > 0"
        @refresh="load"
      />
    </div>

    <div class="card">
      <div class="section-title">结果追问</div>
      <ChatPanel :record-id="recordId" @adopted="load" />
    </div>
  </div>

  <div v-else class="card">
    <el-skeleton :rows="6" animated />
  </div>
</template>

<style scoped>
.head-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}
.head-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}
.rule {
  margin: 0 0 8px;
  font-size: 13px;
  line-height: 1.7;
}
.manual {
  margin: 0;
  font-size: 12.5px;
  color: #b9770e;
}
</style>