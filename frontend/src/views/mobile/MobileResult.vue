<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { fileUrl } from '@/api/fileUrl'
import { wordDownloadUrl } from '@/api/patrolApi'
import { useProgress } from '@/composables/useProgress'
import RiskBadge from '@/components/RiskBadge.vue'

const route = useRoute()
const router = useRouter()
const recordId = String(route.params.id)

const { status, detail, start } = useProgress(recordId)

const finished = computed(() => ['已完成', '部分完成', '失败'].includes(status.value))
const risk = computed(() => detail.value?.risk || null)
const effectiveLevel = computed(() => risk.value?.effective_level || '无')

const photoUrls = computed(() =>
  (detail.value?.photos || []).map((photo) =>
    fileUrl(photo.annotated_url || photo.original_url),
  ),
)

onMounted(() => start())

function back(): void {
  router.push('/m/records')
}

/** 导出 Word 工单。 */
function downloadWord(): void {
  if (!detail.value?.work_order) {
    ElMessage.warning('工单还没生成，请稍候再试')
    return
  }
  const link = document.createElement('a')
  link.href = wordDownloadUrl(recordId)
  link.download = ''
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  ElMessage.success('正在导出 Word 工单')
}
</script>

<template>
  <div class="mobile-result">
    <div class="result-head">
      <el-button text size="small" @click="back">← 返回</el-button>
      <span class="result-title">巡护结果</span>
      <el-tag size="small" :type="finished ? 'success' : 'info'" effect="plain">
        {{ status }}
      </el-tag>
    </div>

    <el-alert
      v-if="detail?.failure_reason"
      type="error"
      :title="detail.failure_reason"
      :closable="false"
      show-icon
    />

    <template v-if="detail">
      <section class="card risk-card">
        <div class="risk-line">
          <RiskBadge :level="effectiveLevel" size="large" />
          <span class="risk-source">{{ risk?.source || '系统判定' }}</span>
        </div>
        <p class="risk-rule">{{ risk?.rule_text || '暂未生成风险判定' }}</p>
      </section>

      <section class="card info-card">
        <div class="info-row">
          <span class="info-label">点位</span>
          <strong class="info-value">{{ detail.patrol.location }}</strong>
        </div>
        <div class="info-row">
          <span class="info-label">巡护人</span>
          <span class="info-value">{{ detail.patrol.inspector }}</span>
        </div>
        <div class="info-row">
          <span class="info-label">时间</span>
          <span class="info-value">{{ detail.patrol.patrol_time }}</span>
        </div>
        <div class="info-row">
          <span class="info-label">编号</span>
          <span class="info-value mono">{{ detail.record_id }}</span>
        </div>
        <div v-if="detail.work_order" class="info-row">
          <span class="info-label">工单号</span>
          <span class="info-value mono">{{ detail.work_order.work_order_no }}</span>
        </div>
      </section>

      <section v-if="photoUrls.length" class="card">
        <h3 class="card-title">现场照片</h3>
        <div class="photo-row">
          <el-image
            v-for="(url, index) in photoUrls"
            :key="index"
            :src="url"
            fit="cover"
            class="photo"
            :preview-src-list="photoUrls"
            :initial-index="index"
            preview-teleported
          />
        </div>
      </section>

      <section v-if="detail.hazards.length || detail.suspects.length" class="card">
        <h3 class="card-title">识别隐患（{{ detail.hazards.length }}）</h3>
        <div v-for="item in detail.hazards" :key="item.hazard_id" class="hazard-row">
          <span class="hazard-name">{{ item.category }}</span>
          <span class="hazard-meta">
            {{ Math.round(item.confidence * 100) }}% · 第 {{ item.photo_seq }} 张
          </span>
        </div>
        <p v-if="!detail.hazards.length" class="muted">未发现明确隐患</p>
        <p v-if="detail.suspects.length" class="suspect-tip">
          另有 {{ detail.suspects.length }} 项疑似隐患，可在 PC 端查看详情
        </p>
      </section>

      <section v-if="detail.clauses.length" class="card">
        <h3 class="card-title">法规依据</h3>
        <div v-for="item in detail.clauses" :key="item.clause_no" class="clause-row">
          <div class="clause-head">{{ item.clause_no }}　·　{{ item.law_name }}</div>
          <p class="clause-text">{{ item.text }}</p>
        </div>
      </section>

      <section v-if="detail.briefing" class="card">
        <h3 class="card-title">巡护简报</h3>
        <p class="briefing">{{ detail.briefing.text }}</p>
      </section>

      <section class="card export-card">
        <el-button
          type="primary"
          class="export-btn"
          :disabled="!detail.work_order"
          @click="downloadWord"
        >
          导出 Word 工单
        </el-button>
        <p v-if="!detail.work_order" class="export-tip">工单生成后即可导出</p>
      </section>

      <p v-if="!finished" class="processing">正在识别与生成工单，请稍候…</p>
    </template>

    <el-empty v-else description="记录加载中…" />
  </div>
</template>

<style scoped>
.mobile-result {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.result-head {
  display: flex;
  align-items: center;
  gap: 10px;
}

.result-title {
  flex: 1;
  font-family: 'Songti SC', 'SimSun', serif;
  font-size: 20px;
  letter-spacing: 1px;
  color: var(--river-900);
}

.risk-card {
  border-left: 3px solid var(--gold-500);
}

.risk-line {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.risk-source {
  font-size: 11px;
  color: var(--ink-400);
}

.risk-rule {
  margin: 8px 0 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--ink-700);
}

.info-card {
  padding: 12px 14px;
}

.info-row {
  display: flex;
  gap: 10px;
  padding: 5px 0;
  font-size: 12.5px;
  color: var(--ink-700);
}

.info-label {
  width: 52px;
  flex: none;
  color: var(--ink-400);
}

.info-value {
  flex: 1;
  word-break: break-all;
}

.card-title {
  margin: 0 0 10px;
  font-size: 14px;
  color: var(--river-900);
}

.photo-row {
  display: flex;
  gap: 8px;
  overflow-x: auto;
}

.photo {
  width: 150px;
  height: 100px;
  flex: none;
  border-radius: 8px;
  border: 1px solid var(--line);
}

.hazard-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 8px 0;
  border-bottom: 1px dashed var(--line);
  font-size: 13px;
}

.hazard-row:last-child {
  border-bottom: none;
}

.hazard-name {
  font-weight: 600;
  color: var(--ink-900);
}

.hazard-meta {
  font-size: 11px;
  color: var(--ink-400);
}

.suspect-tip {
  margin: 8px 0 0;
  font-size: 11px;
  color: var(--gold-700);
}

.clause-row {
  padding: 8px 0;
  border-bottom: 1px dashed var(--line);
}

.clause-row:last-child {
  border-bottom: none;
}

.clause-head {
  font-size: 12px;
  font-weight: 600;
  color: var(--river-900);
}

.clause-text {
  margin: 4px 0 0;
  font-size: 12px;
  line-height: 1.7;
  color: var(--ink-700);
}

.briefing {
  margin: 0;
  font-size: 12.5px;
  line-height: 1.8;
  color: var(--ink-700);
  white-space: pre-wrap;
}

.export-btn {
  width: 100%;
}

.export-tip {
  margin: 8px 0 0;
  text-align: center;
  font-size: 11px;
  color: var(--ink-400);
}

.processing {
  margin: 0;
  text-align: center;
  font-size: 12px;
  color: var(--ink-400);
}

.mono {
  font-family: 'Consolas', monospace;
}
</style>