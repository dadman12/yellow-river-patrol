<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { adjustRisk, retryClauses } from '@/api/patrolApi'
import { useProgress } from '@/composables/useProgress'
import type { RiskLevel } from '@/api/types'
import RiskBadge from '@/components/RiskBadge.vue'
import StepTimeline from '@/components/StepTimeline.vue'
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

const { steps, status, detail, start, refresh } = useProgress(recordId)

const retrying = ref(false)
const adjustVisible = ref(false)
const adjustLevel = ref<RiskLevel>('高')
const adjustReason = ref('')

const finished = computed(() => ['已完成', '部分完成', '失败'].includes(status.value))
const ready = computed(() => !!detail.value?.work_order)
const risk = computed(() => detail.value?.risk || null)

onMounted(() => start())

watch(finished, (value) => {
  if (value) refresh()
})

async function onRetryClauses() {
  retrying.value = true
  try {
    await retryClauses(recordId)
    ElMessage.success('检索成功，已更新法规依据')
    await refresh()
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '检索仍不可用，可稍后重试')
  } finally {
    retrying.value = false
  }
}

function openAdjust() {
  adjustLevel.value = (risk.value?.effective_level as RiskLevel) || '中'
  adjustReason.value = ''
  adjustVisible.value = true
}

async function submitAdjust() {
  if (!adjustReason.value.trim()) {
    ElMessage.warning('请填写调整理由')
    return
  }
  try {
    await adjustRisk(recordId, adjustLevel.value, adjustReason.value.trim())
    ElMessage.success('人工调整已保存，系统原判定保持不变')
    adjustVisible.value = false
    await refresh()
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '调整失败，请重试')
  }
}
</script>

<template>
  <div v-if="detail">
    <div class="head-row">
      <div>
        <h2 class="page-title">
          巡护结果
          <RiskBadge :level="risk?.effective_level" size="large" />
        </h2>
        <p class="page-subtitle">
          {{ detail.patrol.inspector }}　·　{{ detail.patrol.patrol_time }}　·　{{ detail.patrol.location }}
          <span class="mono muted">（{{ detail.record_id }}）</span>
        </p>
      </div>
      <div class="head-actions">
        <el-tag :type="finished ? 'success' : 'info'" effect="plain">{{ status }}</el-tag>
        <el-button size="small" @click="router.push('/records')">记录台账</el-button>
        <el-button size="small" @click="router.push('/dashboard')">返回工作台</el-button>
      </div>
    </div>

    <el-alert
      v-if="detail.failure_reason"
      type="error"
      :closable="false"
      show-icon
      :title="`处理未完成：${detail.failure_reason}`"
    />

    <div class="grid-2">
      <div class="card">
        <div class="section-title">现场照片与标注</div>
        <PhotoGallery :photos="detail.photos" />
      </div>

      <div class="card">
        <div class="section-title">处理进度</div>
        <StepTimeline :steps="steps" />
        <div v-if="detail.degradations.length" class="degraded">
          <el-tag v-for="item in detail.degradations" :key="item.step" type="warning" size="small">
            {{ item.step }}：{{ item.reason }}
          </el-tag>
        </div>
      </div>
    </div>

    <div v-if="detail.videos?.length" class="card">
      <div class="section-title">现场视频与研判</div>
      <VideoPanel :record-id="recordId" :videos="detail.videos" @analyzed="refresh" />
    </div>

    <div class="card">
      <div class="section-title">风险判定</div>
      <div v-if="risk" class="risk-row">
        <RiskBadge :level="risk.effective_level" />
        <div class="risk-text">
          <p>{{ risk.rule_text }}</p>
          <p v-if="risk.manual_adjust" class="manual">
            人工调整：{{ risk.manual_adjust.operator }} — {{ risk.manual_adjust.reason }}
            <span class="muted">（系统原判定 {{ risk.system_level }} 保持不变）</span>
          </p>
          <p v-if="risk.needs_review" class="review">依据不足，请人工复核。</p>
        </div>
        <el-button size="small" plain @click="openAdjust">人工调整</el-button>
      </div>
      <el-empty v-else description="风险判定尚未生成" :image-size="50" />
    </div>

    <div class="card">
      <div class="section-title">隐患清单</div>
      <HazardTable :hazards="detail.hazards" :suspects="detail.suspects" />
    </div>

    <div class="card">
      <div class="section-title">法规依据</div>
      <ClausePanel
        :clauses="detail.clauses"
        :status="detail.clause_status"
        :retrying="retrying"
        @retry="onRetryClauses"
      />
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
        :ready="ready"
        :export-status="detail.export_status"
        :has-degradation="detail.degradations.length > 0"
        @refresh="refresh"
      />
    </div>

    <div class="card">
      <div class="section-title">结果追问</div>
      <ChatPanel :record-id="recordId" @adopted="refresh" />
    </div>

    <el-dialog v-model="adjustVisible" title="人工调整风险等级" width="480px">
      <el-form label-width="80px">
        <el-form-item label="系统判定">
          <RiskBadge :level="risk?.system_level" size="small" />
        </el-form-item>
        <el-form-item label="调整为">
          <el-select v-model="adjustLevel" style="width: 160px">
            <el-option v-for="level in ['高', '中', '低', '无']" :key="level" :label="level" :value="level" />
          </el-select>
        </el-form-item>
        <el-form-item label="调整理由" required>
          <el-input v-model="adjustReason" type="textarea" :rows="3" maxlength="100" show-word-limit />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="adjustVisible = false">取消</el-button>
        <el-button type="primary" @click="submitAdjust">保存调整</el-button>
      </template>
    </el-dialog>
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
.risk-row {
  display: flex;
  align-items: flex-start;
  gap: 16px;
}
.risk-text {
  flex: 1;
}
.risk-text p {
  margin: 0 0 6px;
  font-size: 13px;
  line-height: 1.7;
}
.manual {
  color: #b9770e;
}
.review {
  color: #c0392b;
}
.degraded {
  margin-top: 12px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
</style>