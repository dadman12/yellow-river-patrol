<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { fileUrl } from '@/api/fileUrl'
import { analyzeVideo, getPatrol, reviewVideo } from '@/api/patrolApi'
import { getVisionMode } from '@/api/visionApi'
import type { VisionModeOption } from '@/api/visionApi'
import type { VideoAnalysisView, VideoView } from '@/api/types'

const props = defineProps<{ recordId: string; videos: VideoView[] }>()
const emit = defineEmits<{ (e: 'analyzed'): void }>()

const video = computed(() => props.videos[0] || null)
const analysis = ref<VideoAnalysisView>({})
const conclusion = ref('')
const analyzing = ref(false)
const saving = ref(false)
const visionMode = ref('')
const visionOptions = ref<VisionModeOption[]>([])

onMounted(async () => {
  try {
    const info = await getVisionMode()
    visionOptions.value = info.options
    // 未在可选项中的模式（如 auto）交给后端默认处理
    visionMode.value = info.options.some((item) => item.mode === info.current) ? info.current : ''
  } catch {
    visionOptions.value = []
  }
  if (video.value && (notAnalyzed.value || running.value)) startPoll()
})

function syncFromProps(): void {
  const current = props.videos[0]?.analysis || {}
  analysis.value = current
  conclusion.value = current.manual_review?.conclusion || ''
}

watch(() => props.videos, syncFromProps, { deep: true, immediate: true })

const riskType = computed<'danger' | 'warning' | 'primary' | 'success' | 'info'>(() => {
  switch (analysis.value.summary?.risk_level) {
    case '高':
      return 'danger'
    case '中':
      return 'warning'
    case '低':
      return 'primary'
    case '无':
      return 'success'
    default:
      return 'info'
  }
})

const failed = computed(() => analysis.value.status === 'failed')
const running = computed(() => analysis.value.status === 'running')
const partial = computed(() => analysis.value.status === 'partial')
const notAnalyzed = computed(() => !analysis.value.status)

let pollTimer = 0
let pollCount = 0

function stopPoll(): void {
  if (pollTimer) {
    window.clearInterval(pollTimer)
    pollTimer = 0
  }
}

async function pollAnalysis(): Promise<void> {
  try {
    const detail = await getPatrol(props.recordId)
    const current = detail.videos?.[0]?.analysis
    if (!current) return
    if (current.status && current.status !== 'running') {
      analysis.value = current
      conclusion.value = current.manual_review?.conclusion || ''
      stopPoll()
      emit('analyzed')
    }
  } catch {
    // 轮询失败不打扰用户，下一次继续
  }
}

function startPoll(): void {
  stopPoll()
  pollCount = 0
  pollTimer = window.setInterval(async () => {
    pollCount += 1
    if (pollCount > 200) {
      stopPoll()
      return
    }
    await pollAnalysis()
  }, 3000)
}

onBeforeUnmount(stopPoll)

function frameUrl(seq?: number | null): string {
  return seq ? fileUrl(`/api/v1/files/original/${props.recordId}/${seq}.jpg`) : ''
}

async function runAnalyze(): Promise<void> {
  analyzing.value = true
  try {
    analysis.value = await analyzeVideo(props.recordId, visionMode.value || undefined)
    conclusion.value = analysis.value.manual_review?.conclusion || ''
    if (analysis.value.status === 'failed') {
      ElMessage.warning('视频识别失败，已保留原结果，可重试或改人工研判')
    } else {
      ElMessage.success('视频 AI 分析完成，隐患已纳入风险与工单')
    }
    emit('analyzed')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '视频分析失败')
  } finally {
    analyzing.value = false
  }
}

async function saveReview(): Promise<void> {
  if (!conclusion.value.trim()) {
    ElMessage.warning('请填写人工研判结论')
    return
  }
  saving.value = true
  try {
    analysis.value = await reviewVideo(props.recordId, conclusion.value.trim())
    ElMessage.success('人工研判已保存')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '保存失败，请重试')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div v-if="video" class="video-panel">
    <video class="player" :src="fileUrl(video.video_url)" controls playsinline preload="metadata"></video>

    <div class="video-meta">
      <span>{{ video.file_name }}</span>
      <span v-if="video.duration_seconds">时长 {{ video.duration_seconds }} 秒</span>
      <span v-if="video.size_bytes">{{ (video.size_bytes / 1024 / 1024).toFixed(1) }} MB</span>
    </div>

    <div class="toolbar">
      <el-button size="small" type="primary" :loading="analyzing" @click="runAnalyze">
        {{ analyzing ? '抽帧分析中…' : 'AI 抽帧分析' }}
      </el-button>
      <el-select v-model="visionMode" size="small" style="width: 140px" :disabled="analyzing">
        <el-option label="系统默认" value="" />
        <el-option
          v-for="item in visionOptions"
          :key="item.mode"
          :label="item.label"
          :value="item.mode"
          :disabled="!item.available"
        />
      </el-select>
      <span class="hint">AI 分析基于视频关键帧，结果需人工复核</span>
    </div>

    <el-alert
      v-if="failed"
      title="视频识别失败：模型未返回有效结果，当前未计入风险与工单"
      type="error"
      :closable="false"
      show-icon
    />
    <el-alert
      v-else-if="running"
      title="正在自动抽帧分析，完成后会自动刷新…"
      type="info"
      :closable="false"
      show-icon
    />
    <el-alert
      v-else-if="notAnalyzed"
      title="上传后会自动抽帧分析；也可手动选择模型重新分析"
      type="info"
      :closable="false"
      show-icon
    />
    <el-alert
      v-else-if="partial"
      :title="`部分关键帧识别失败（${analysis.failed_frames?.length || 0} 帧），结果仅供参考`"
      type="warning"
      :closable="false"
      show-icon
    />
    <el-alert
      v-if="analysis.retry_failed"
      :title="`本次重跑失败，已保留上次结果：${analysis.retry_failed_reason || '识别失败'}`"
      type="warning"
      :closable="false"
      show-icon
    />
    <el-alert
      v-if="analysis.demo_note"
      :title="analysis.demo_note"
      type="warning"
      :closable="false"
      show-icon
    />

    <div v-if="analysis.summary" class="summary">
      <div class="summary-row">
        <span class="label">AI 汇总风险</span>
        <el-tag :type="riskType" effect="dark">
          {{ analysis.summary.risk_level || '无' }}风险
        </el-tag>
      </div>
      <div class="summary-row">
        <span class="label">疑似类别</span>
        <span v-if="analysis.summary.categories?.length" class="tags">
          <el-tag
            v-for="name in analysis.summary.categories"
            :key="name"
            size="small"
            effect="plain"
          >
            {{ name }}
          </el-tag>
        </span>
        <span v-else class="hint">{{ failed ? '识别失败，无法判定' : '未发现明显目标' }}</span>
      </div>
      <p class="rule">{{ analysis.summary.rule_text }}</p>
      <p class="hint">
        {{ analysis.provider || '未知模型' }} · 识别 {{ analysis.analyzed_frames || 0 }} 帧
        <span v-if="analysis.elapsed_ms"> · {{ (analysis.elapsed_ms / 1000).toFixed(1) }} 秒</span>
        <span v-if="analysis.summary.hazard_count">
          · 视频隐患 {{ analysis.summary.hazard_count }} 项已计入风险与工单
        </span>
      </p>

      <div v-if="analysis.frames?.length" class="frames">
        <div v-for="(frame, index) in analysis.frames" :key="frame.index ?? index" class="frame-row">
          <img
            v-if="frame.photo_seq"
            class="frame-thumb"
            :src="frameUrl(frame.photo_seq)"
            alt="视频关键帧"
          />
          <span class="frame-time">{{ frame.second }}s</span>
          <span class="frame-targets">
            <template v-if="frame.parse_status === 'failed'">
              识别失败：{{ frame.parse_note || '模型无返回' }}
            </template>
            <template v-else>
              {{
                frame.targets.length
                  ? frame.targets
                      .map((item) => `${item.category} ${(item.confidence * 100).toFixed(0)}%`)
                      .join('、')
                  : '无目标'
              }}
            </template>
          </span>
        </div>
      </div>
    </div>

    <div class="review">
      <div class="section-title">人工研判</div>
      <el-input
        v-model="conclusion"
        type="textarea"
        :rows="3"
        maxlength="500"
        show-word-limit
        placeholder="结合视频画面填写人工判断：隐患位置、规模、处置建议等"
      />
      <div class="review-actions">
        <el-button size="small" type="success" :loading="saving" @click="saveReview">
          保存人工研判
        </el-button>
        <span v-if="analysis.manual_review" class="hint">
          已由 {{ analysis.manual_review.operator }} 于
          {{ analysis.manual_review.reviewed_at }} 研判
        </span>
      </div>
    </div>
  </div>
  <el-empty v-else description="该记录未上传视频" :image-size="56" />
</template>

<style scoped>
.video-panel {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.player {
  display: block;
  width: 100%;
  max-height: 420px;
  border-radius: 8px;
  background: #0f1b22;
}

.video-meta {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
  font-size: 11px;
  color: var(--ink-400);
}

.toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.hint {
  font-size: 11px;
  color: var(--ink-400);
}

.summary {
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #fbf7ef;
}

.summary-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 7px;
  font-size: 12px;
  color: var(--ink-600);
}

.summary-row .label {
  min-width: 76px;
  color: var(--ink-700);
}

.tags {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

.rule {
  margin: 2px 0 0;
  font-size: 12px;
  line-height: 1.7;
  color: var(--ink-600);
}

.frames {
  display: flex;
  flex-direction: column;
  gap: 5px;
  margin-top: 9px;
  max-height: 180px;
  overflow-y: auto;
}

.frame-row {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 11px;
  color: var(--ink-600);
}

.frame-thumb {
  width: 88px;
  height: 50px;
  object-fit: cover;
  border-radius: 4px;
  border: 1px solid var(--line);
  flex: none;
}

.frame-time {
  width: 42px;
  flex: none;
  font-family: 'Consolas', monospace;
  color: var(--gold-700);
}

.frame-targets {
  line-height: 1.5;
}

.review {
  padding-top: 8px;
  border-top: 1px dashed var(--line);
}

.review-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 8px;
  flex-wrap: wrap;
}
</style>