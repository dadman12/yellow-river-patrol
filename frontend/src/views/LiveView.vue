<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { detectLiveFrame, liveCapabilities } from '@/api/liveApi'
import { submitPatrol } from '@/api/patrolApi'
import { getVisionMode } from '@/api/visionApi'
import type { LiveFrameResult, LiveTarget } from '@/api/types'
import type { VisionModeOption } from '@/api/visionApi'

type SourceMode = 'camera' | 'file'

const CATEGORY_COLORS: Record<string, string> = {
  河道漂浮垃圾: '#007bff',
  堤岸破损: '#ff8000',
  排污口: '#dc143c',
  岸边违规堆物: '#800080',
  河道违建: '#00965a',
}

const videoRef = ref<HTMLVideoElement | null>(null)
const fileInputRef = ref<HTMLInputElement | null>(null)
const canvasRef = ref<HTMLCanvasElement | null>(null)

const sourceMode = ref<SourceMode>('camera')
const hasVideo = ref(false)
const cameraOn = ref(false)
const detecting = ref(false)
const busy = ref(false)
const frameSeq = ref(0)
const frameCount = ref(0)
const intervalMs = ref(1500)
const latest = ref<LiveFrameResult | null>(null)
const errorText = ref('')
const capability = ref<{ provider: string; ready: boolean; max_frame_mb: number; note: string } | null>(null)
const visionMode = ref('')
const visionOptions = ref<VisionModeOption[]>([])
const router = useRouter()

// 当前实际生效的识别方式：优先取最近一帧返回的 provider，切换模型后立即反映
const currentProvider = computed(
  () => latest.value?.provider || visionMode.value || capability.value?.provider || '',
)

// 抓拍存档：把当前画面作为现场照片提交，生成正式巡护记录
const archiveVisible = ref(false)
const archiveSubmitting = ref(false)
const archiveBlob = ref<Blob | null>(null)
const archiveModes = ref<string[]>([])
const archiveForm = ref({ inspector: '', location: '', remark: '' })
const archivePreview = ref('')
let archivePreviewUrl = ''

type SnapshotItem = {
  id: string
  time: string
  image: string
  risk: string
  note: string
  recordId?: string
}

const alerts = ref<Array<{ time: string; risk: string; summary: string }>>([])
const snapshots = ref<SnapshotItem[]>([])

// 视频播放控制与抓拍定格
const videoPaused = ref(false)
const archivePausedVideo = ref(false)
const snapshotVisible = ref(false)
const snapshotPreview = ref<SnapshotItem | null>(null)

let stream: MediaStream | null = null
let timer = 0
let fileUrl = ''

const riskTagType = computed<'danger' | 'warning' | 'primary' | 'success' | 'info'>(() => {
  switch (latest.value?.risk_level) {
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

function color(category: string): string {
  return CATEGORY_COLORS[category] || '#d68910'
}

function labelWidth(target: LiveTarget): number {
  return Math.max(96, Math.min(230, target.category.length * 14 + 52))
}

/** 从当前视频画面抓取一帧（统一缩放到 960 宽，降低传输与推理耗时）。 */
function captureFrame(): Promise<Blob | null> {
  const video = videoRef.value
  const canvas = canvasRef.value
  if (!video || !canvas || !video.videoWidth) return Promise.resolve(null)

  const width = 960
  const height = Math.max(1, Math.round((video.videoHeight / video.videoWidth) * width))
  canvas.width = width
  canvas.height = height
  const context = canvas.getContext('2d')
  if (!context) return Promise.resolve(null)
  context.drawImage(video, 0, 0, width, height)

  return new Promise((resolve) => {
    canvas.toBlob((blob) => resolve(blob), 'image/jpeg', 0.72)
  })
}

let abortController: AbortController | null = null

async function detectOnce(): Promise<void> {
  if (!detecting.value || busy.value) return
  const blob = await captureFrame()
  if (!blob || !detecting.value) return

  busy.value = true
  frameSeq.value += 1
  const controller = new AbortController()
  abortController = controller

  try {
    const result = await detectLiveFrame(blob, frameSeq.value, controller.signal, visionMode.value)
    // 停止后迟到的响应直接丢弃，避免界面继续跳结果
    if (!detecting.value) return

    latest.value = result
    frameCount.value += 1
    errorText.value = result.success ? '' : result.parse_note || '帧识别失败，请人工复核'
    if (result.risk_level === '高') {
      alerts.value.unshift({
        time: new Date().toLocaleTimeString('zh-CN', { hour12: false }),
        risk: result.risk_level,
        summary: result.targets.map((item) => item.category).join('、') || '高风险目标',
      })
      alerts.value = alerts.value.slice(0, 8)
    }
  } catch (error) {
    const name = (error as Error)?.name
    if (name === 'AbortError' || name === 'CanceledError') {
      return
    }
    errorText.value = error instanceof Error ? error.message : '实时检测失败'
    stopDetect()
  } finally {
    if (abortController === controller) {
      abortController = null
    }
    busy.value = false
  }
}

function startTimer(): void {
  stopTimer()
  timer = window.setInterval(detectOnce, intervalMs.value)
}

function stopTimer(): void {
  if (timer) {
    window.clearInterval(timer)
    timer = 0
  }
}

async function startDetect(): Promise<void> {
  if (detecting.value) return

  const video = videoRef.value
  if (!video || !video.videoWidth) {
    ElMessage.warning('请先开启摄像头或选择本地视频')
    return
  }
  if (video.paused) {
    await video.play().catch(() => undefined)
  }

  errorText.value = ''
  detecting.value = true
  await detectOnce()
  if (detecting.value) {
    startTimer()
  }
  ElMessage.success('AI 已开始逐帧判断')
}

function stopDetect(): void {
  detecting.value = false
  stopTimer()
  if (abortController) {
    abortController.abort()
    abortController = null
  }
  // 只停止自动抓拍，视频画面继续播放，巡检过程不中断
}

async function openCamera(): Promise<void> {
  if (!navigator.mediaDevices?.getUserMedia) {
    ElMessage.error('当前浏览器不支持摄像头访问，可选择本地真实视频')
    return
  }
  closeCamera()
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      video: { width: { ideal: 1280 }, height: { ideal: 720 } },
      audio: false,
    })
    const video = videoRef.value
    if (video) {
      video.removeAttribute('src')
      video.srcObject = stream
      await video.play()
    }
    cameraOn.value = true
    hasVideo.value = true
    sourceMode.value = 'camera'
    latest.value = null
  } catch {
    ElMessage.error('无法访问摄像头，请检查浏览器权限，或选择本地真实视频')
  }
}

function closeCamera(): void {
  stopDetect()
  if (stream) {
    stream.getTracks().forEach((track) => track.stop())
    stream = null
  }
  if (videoRef.value && (cameraOn.value || sourceMode.value === 'camera')) {
    videoRef.value.srcObject = null
    hasVideo.value = false
  }
  cameraOn.value = false
}

function chooseFile(): void {
  fileInputRef.value?.click()
}

function onFileChange(event: Event): void {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return

  closeCamera()
  stopDetect()
  if (fileUrl) URL.revokeObjectURL(fileUrl)
  fileUrl = URL.createObjectURL(file)

  const video = videoRef.value
  if (video) {
    video.srcObject = null
    video.src = fileUrl
    video.loop = true
    video.play().catch(() => undefined)
  }
  sourceMode.value = 'file'
  hasVideo.value = true
  latest.value = null
  frameSeq.value = 0
  frameCount.value = 0
  ElMessage.success(`已加载视频：${file.name}`)
}

function onModeChange(mode: SourceMode): void {
  stopDetect()
  latest.value = null
  if (mode !== 'camera') {
    closeCamera()
  }
  if (mode === 'camera' && !cameraOn.value) {
    ElMessage.info('请点击“开启摄像头”；无摄像头时可选择本地真实视频')
  }
  if (mode === 'file' && !fileUrl) {
    chooseFile()
  }
}

/** 抓拍当前画面与检测结果，保存在本机浏览器。 */
function snapshot(): void {
  const video = videoRef.value
  if (!video || !video.videoWidth) {
    ElMessage.warning('当前没有可抓拍的视频画面')
    return
  }
  const canvas = document.createElement('canvas')
  canvas.width = video.videoWidth
  canvas.height = video.videoHeight
  canvas.getContext('2d')?.drawImage(video, 0, 0, canvas.width, canvas.height)
  const image = canvas.toDataURL('image/jpeg', 0.8)

  snapshots.value.unshift({
    id: `snap_${Date.now()}`,
    time: new Date().toLocaleString('zh-CN', { hour12: false }),
    image,
    risk: latest.value?.risk_level || '未检测',
    note: latest.value?.targets.map((item) => item.category).join('、') || '未发现目标',
  })
  snapshots.value = snapshots.value.slice(0, 6)
  persistSnapshots()
  ElMessage.success('已抓拍存档')
}

function loadSnapshots(): void {
  try {
    const raw = localStorage.getItem('hh_live_snapshots')
    if (raw) {
      snapshots.value = (JSON.parse(raw) as typeof snapshots.value).slice(0, 6)
    }
  } catch {
    snapshots.value = []
  }
}

/** 打开抓拍存档：先抓当前帧，再填写巡护信息并选择识别模型。 */
async function openArchive(): Promise<void> {
  const video = videoRef.value
  if (!video || !video.videoWidth) {
    ElMessage.warning('当前没有可抓拍的视频画面')
    return
  }
  // 抓拍必须先定格：暂停播放再取当前帧，避免抓到跳帧
  if (!video.paused) {
    video.pause()
    archivePausedVideo.value = true
  }
  const blob = await captureFrame()
  if (!blob) {
    ElMessage.warning('抓拍失败，请重试')
    return
  }

  archiveBlob.value = blob
  if (archivePreviewUrl) URL.revokeObjectURL(archivePreviewUrl)
  archivePreviewUrl = URL.createObjectURL(blob)
  archivePreview.value = archivePreviewUrl
  archiveModes.value = archiveModes.value.length
    ? archiveModes.value
    : [visionMode.value].filter(Boolean)
  archiveVisible.value = true
}

function keepLocalSnapshot(recordId: string): void {
  const video = videoRef.value
  if (!video || !video.videoWidth) return

  const canvas = document.createElement('canvas')
  canvas.width = video.videoWidth
  canvas.height = video.videoHeight
  canvas.getContext('2d')?.drawImage(video, 0, 0, canvas.width, canvas.height)

  snapshots.value.unshift({
    id: recordId,
    recordId,
    time: new Date().toLocaleString('zh-CN', { hour12: false }),
    image: canvas.toDataURL('image/jpeg', 0.8),
    risk: latest.value?.risk_level || '已提交',
    note: latest.value?.targets.map((item) => item.category).join('、') || '已提交巡护记录',
  })
  snapshots.value = snapshots.value.slice(0, 6)
  persistSnapshots()
}

/** 提交抓拍画面，生成正式巡护记录并跳转结果页。 */
async function submitArchive(): Promise<void> {
  const inspector = archiveForm.value.inspector.trim()
  const location = archiveForm.value.location.trim()
  if (inspector.length < 2) {
    ElMessage.warning('请填写巡护人（至少 2 个字符）')
    return
  }
  if (location.length < 2) {
    ElMessage.warning('请填写巡护点位（至少 2 个字符）')
    return
  }

  const blob = archiveBlob.value
  if (!blob) {
    ElMessage.warning('请先抓拍当前画面')
    return
  }

  const usedModes = archiveModes.value.length
    ? archiveModes.value
    : [visionMode.value].filter(Boolean)
  if (usedModes.includes('mock')) {
    ElMessage.warning('当前选择演示识别（mock），结果不能写入正式记录，请切换到真实模型后重试')
    return
  }

  archiveSubmitting.value = true
  try {
    const file = new File([blob], `live_${Date.now()}.jpg`, { type: 'image/jpeg' })
    const accepted = await submitPatrol({
      inspector,
      location,
      remark: archiveForm.value.remark.trim(),
      photos: [file],
      visionModes: archiveModes.value,
    })
    keepLocalSnapshot(accepted.record_id)
    archiveVisible.value = false
    ElMessage.success('抓拍已存档，正在生成巡护记录')
    router.push(`/result/${accepted.record_id}`)
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '提交失败，请重试')
  } finally {
    archiveSubmitting.value = false
  }
}

/** 播放 / 暂停当前视频画面。 */
function togglePlay(): void {
  const video = videoRef.value
  if (!video) return
  if (video.paused) {
    video.play().catch(() => undefined)
  } else {
    video.pause()
  }
}

/** 取消当前摄像头画面或本地视频，回到初始状态。 */
function clearVideo(): void {
  stopDetect()
  const video = videoRef.value
  if (video) {
    video.pause()
    video.removeAttribute('src')
    video.srcObject = null
    video.load()
  }
  if (stream) {
    stream.getTracks().forEach((track) => track.stop())
    stream = null
  }
  if (fileUrl) {
    URL.revokeObjectURL(fileUrl)
    fileUrl = ''
  }
  hasVideo.value = false
  cameraOn.value = false
  sourceMode.value = 'camera'
  latest.value = null
  frameSeq.value = 0
  frameCount.value = 0
  errorText.value = ''
  videoPaused.value = false
  ElMessage.success('已取消当前视频')
}

/** 关闭抓拍弹窗时恢复此前暂停的画面。 */
function cancelArchive(): void {
  archiveVisible.value = false
  if (archivePausedVideo.value) {
    archivePausedVideo.value = false
    videoRef.value?.play().catch(() => undefined)
  }
}

function openSnapshot(item: SnapshotItem): void {
  snapshotPreview.value = item
  snapshotVisible.value = true
}

function gotoSnapshotRecord(): void {
  const recordId = snapshotPreview.value?.recordId
  if (!recordId) return
  snapshotVisible.value = false
  router.push(`/records/${recordId}`)
}

/** 把当前抓拍存档写入本机浏览器缓存。 */
function persistSnapshots(): void {
  try {
    localStorage.setItem('hh_live_snapshots', JSON.stringify(snapshots.value))
  } catch {
    // 本地存储已满时忽略，不影响当前抓拍展示
  }
}

/** 删除单条抓拍存档（只删本机缓存，不影响已提交的巡护记录）。 */
function deleteSnapshot(item: SnapshotItem): void {
  snapshots.value = snapshots.value.filter((snapshot) => snapshot.id !== item.id)
  persistSnapshots()
  if (snapshotPreview.value?.id === item.id) {
    snapshotPreview.value = null
    snapshotVisible.value = false
  }
  ElMessage.success('已删除这条抓拍存档')
}

/** 删除当前弹窗里展示的这条存档。 */
function deleteCurrentSnapshot(): void {
  const item = snapshotPreview.value
  if (!item) return
  deleteSnapshot(item)
}

/** 清空全部抓拍存档（只清本机缓存，不影响已提交的巡护记录）。 */
function clearSnapshots(): void {
  snapshots.value = []
  snapshotPreview.value = null
  snapshotVisible.value = false
  try {
    localStorage.removeItem('hh_live_snapshots')
  } catch {
    // 本地存储不可写时忽略
  }
  ElMessage.success('已清空抓拍存档')
}

watch(intervalMs, () => {
  if (detecting.value) {
    startTimer()
  }
})

async function loadVisionMode(): Promise<void> {
  try {
    const info = await getVisionMode()
    visionMode.value = info.current
    visionOptions.value = info.options
  } catch {
    // 旧后端没有该接口时保持默认
  }
}

function changeVisionMode(mode: string): void {
  if (!mode) return
  // 只影响本页后续的实时判断，不改全局设置，避免与其他页面正在进行的分析互相覆盖
  stopDetect()
  latest.value = null
  const label = visionOptions.value.find((item) => item.mode === mode)?.label || mode
  ElMessage.success(`本次实时判断改用${label}`)
}

onMounted(async () => {
  loadSnapshots()
  try {
    capability.value = await liveCapabilities()
  } catch {
    capability.value = null
  }
  await loadVisionMode()
  if (!archiveModes.value.length && visionMode.value) {
    archiveModes.value = [visionMode.value]
  }
})

onBeforeUnmount(() => {
  stopDetect()
  closeCamera()
  if (fileUrl) URL.revokeObjectURL(fileUrl)
  if (archivePreviewUrl) URL.revokeObjectURL(archivePreviewUrl)
})
</script>

<template>
  <div class="live-page">
    <div class="live-head">
      <div>
        <h2 class="page-title">视频巡护</h2>
        <p class="page-subtitle">
          接入摄像头实时画面，或选择本地拍摄的河道视频，由 AI 逐帧判断隐患并叠加检测框。
        </p>
      </div>
      <el-tag :type="currentProvider === 'mock' ? 'warning' : 'success'" effect="plain">
        {{ currentProvider === 'mock' ? '演示识别（假数据）' : '真实识别' }}
      </el-tag>
    </div>

    <div class="card control-bar">
      <el-radio-group v-model="sourceMode" :disabled="detecting" @change="onModeChange">
        <el-radio-button value="camera">摄像头</el-radio-button>
        <el-radio-button value="file">本地视频</el-radio-button>
      </el-radio-group>

      <el-button v-if="!cameraOn" type="primary" plain @click="openCamera">开启摄像头</el-button>
      <el-button v-else @click="closeCamera">关闭摄像头</el-button>
      <el-button @click="chooseFile">选择本地视频</el-button>

      <span class="control-sep"></span>

      <span class="control-label">识别方式</span>
      <el-select
        v-model="visionMode"
        style="width: 150px"
        :disabled="detecting"
        @change="changeVisionMode"
      >
        <el-option
          v-for="item in visionOptions"
          :key="item.mode"
          :label="item.label"
          :value="item.mode"
          :disabled="!item.available"
        />
      </el-select>

      <span class="control-sep"></span>

      <span class="control-label">检测间隔</span>
      <el-select v-model="intervalMs" style="width: 100px" :disabled="detecting">
        <el-option :value="1000" label="1 秒" />
        <el-option :value="1500" label="1.5 秒" />
        <el-option :value="2000" label="2 秒" />
      </el-select>

      <el-button v-if="!detecting" type="success" :disabled="!hasVideo" @click="startDetect">
        开始 AI 检测
      </el-button>
      <el-button v-else type="danger" plain @click="stopDetect">停止检测</el-button>
      <el-button :disabled="!hasVideo" @click="openArchive">抓拍存档</el-button>
      <el-button v-if="hasVideo" @click="togglePlay">{{ videoPaused ? '播放' : '暂停' }}</el-button>
      <el-button v-if="hasVideo" plain @click="clearVideo">取消视频</el-button>

      <input
        ref="fileInputRef"
        type="file"
        accept="video/*"
        class="hidden-input"
        @change="onFileChange"
      />
    </div>

    <div class="live-main">
      <div class="video-card">
        <div class="video-stage">
          <video
            ref="videoRef"
            class="video-el"
            autoplay
            muted
            playsinline
            loop
            @play="videoPaused = false"
            @pause="videoPaused = true"
          ></video>

          <svg
            v-if="latest?.targets?.length"
            class="overlay"
            :viewBox="`0 0 ${latest.width} ${latest.height}`"
            preserveAspectRatio="none"
          >
            <g v-for="(target, index) in latest.targets" :key="index">
              <rect
                :x="target.bbox[0]"
                :y="target.bbox[1]"
                :width="Math.max(1, target.bbox[2] - target.bbox[0])"
                :height="Math.max(1, target.bbox[3] - target.bbox[1])"
                :stroke="color(target.category)"
                fill="none"
                stroke-width="3"
              />
              <rect
                :x="target.bbox[0]"
                :y="Math.max(0, target.bbox[1] - 22)"
                :width="labelWidth(target)"
                height="22"
                :fill="color(target.category)"
              />
              <text
                :x="target.bbox[0] + 6"
                :y="Math.max(15, target.bbox[1] - 6)"
                fill="#ffffff"
                font-size="13"
              >
                {{ target.category }} {{ (target.confidence * 100).toFixed(0) }}%
              </text>
            </g>
          </svg>

          <div v-if="!hasVideo" class="video-placeholder">
            <div class="placeholder-icon">▷</div>
            <div>开启摄像头或选择本地视频</div>
            <div class="placeholder-tip">无摄像头时，可选择本地拍摄的河道视频进行 AI 判断</div>
          </div>

          <div v-if="detecting" class="video-badge">AI 判断中 · 第 {{ frameSeq }} 帧</div>
        </div>

        <div class="video-footer">
          <span>帧经本机后端处理；大模型模式下会转发至配置的模型服务</span>
          <span v-if="latest">{{ latest.provider }} · {{ latest.elapsed_ms }} ms</span>
        </div>
      </div>

      <div class="card detect-panel">
        <div class="panel-head">
          <span class="panel-title">AI 实时判断</span>
          <el-tag :type="riskTagType" effect="dark">{{ latest?.risk_level || '待检测' }}风险</el-tag>
        </div>
        <div class="panel-meta">
          已判断 {{ frameCount }} 帧
          <span v-if="latest">　·　当前帧 {{ latest.target_count }} 个目标</span>
        </div>
        <p class="risk-reason">{{ latest?.risk_reason || '开启摄像头或本地视频后开始判断' }}</p>

        <div class="target-list">
          <div v-for="(target, index) in latest?.targets || []" :key="index" class="target-item">
            <span class="target-dot" :style="{ background: color(target.category) }"></span>
            <span class="target-name">{{ target.category }}</span>
            <span class="target-conf">{{ (target.confidence * 100).toFixed(0) }}%</span>
            <span class="target-area">{{ (target.area_ratio * 100).toFixed(1) }}%</span>
          </div>
          <el-empty
            v-if="!latest?.targets?.length"
            :description="latest ? '当前帧未发现隐患' : '等待视频画面'"
            :image-size="54"
          />
        </div>

        <el-alert
          v-if="latest?.demo_note"
          :title="latest.demo_note"
          type="info"
          :closable="false"
          show-icon
          class="demo-note"
        />
        <p v-if="errorText" class="panel-error">{{ errorText }}</p>
      </div>
    </div>

    <div class="live-bottom">
      <div class="card alert-card">
        <div class="section-title">实时告警</div>
        <div v-if="alerts.length" class="alert-list">
          <div v-for="(item, index) in alerts" :key="index" class="alert-row">
            <span class="alert-time">{{ item.time }}</span>
            <el-tag type="danger" size="small" effect="plain">{{ item.risk }}风险</el-tag>
            <span class="alert-summary">{{ item.summary }}</span>
          </div>
        </div>
        <el-empty v-else description="暂无高风险告警" :image-size="52" />
      </div>

      <div class="card snapshot-card">
        <div class="section-title snapshot-head">
          <span>抓拍存档</span>
          <el-popconfirm
            v-if="snapshots.length"
            title="清空全部抓拍存档？只删除本机缓存，不影响已提交的巡护记录。"
            confirm-button-text="清空"
            cancel-button-text="取消"
            @confirm="clearSnapshots"
          >
            <template #reference>
              <el-button link type="danger" size="small">清空存档</el-button>
            </template>
          </el-popconfirm>
        </div>
        <div v-if="snapshots.length" class="snapshot-grid">
          <figure
            v-for="item in snapshots"
            :key="item.id"
            class="snapshot-item clickable"
            @click="openSnapshot(item)"
          >
            <img :src="item.image" :alt="item.time" />
            <figcaption>
              <span class="snapshot-text">
                {{ item.time }}　·　{{ item.risk }}风险　·　{{ item.note }}
              </span>
              <button
                type="button"
                class="snapshot-del"
                title="删除这条抓拍存档"
                @click.stop="deleteSnapshot(item)"
              >
                删除
              </button>
            </figcaption>
          </figure>
        </div>
        <el-empty v-else description="检测过程中可抓拍留证" :image-size="52" />
      </div>
    </div>

    <canvas ref="canvasRef" class="hidden-canvas"></canvas>

    <el-dialog v-model="snapshotVisible" title="抓拍留证" width="720px">
      <img
        v-if="snapshotPreview"
        :src="snapshotPreview.image"
        class="snapshot-large"
        :alt="snapshotPreview.time"
      />
      <p v-if="snapshotPreview" class="snapshot-meta">
        {{ snapshotPreview.time }}　·　{{ snapshotPreview.risk }}风险　·　{{ snapshotPreview.note }}
      </p>
      <template #footer>
        <el-button v-if="snapshotPreview?.recordId" type="primary" @click="gotoSnapshotRecord">
          查看巡护记录
        </el-button>
        <el-button v-if="snapshotPreview" type="danger" plain @click="deleteCurrentSnapshot">
          删除这条存档
        </el-button>
        <el-button @click="snapshotVisible = false">关闭</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="archiveVisible"
      title="抓拍存档 · 生成巡护记录"
      width="540px"
      @closed="cancelArchive"
    >
      <div class="archive-preview">
        <img v-if="archivePreview" :src="archivePreview" alt="当前抓拍画面" />
      </div>
      <el-form label-width="88px" label-position="left">
        <el-form-item label="巡护人" required>
          <el-input v-model="archiveForm.inspector" maxlength="20" placeholder="如：马建国" />
        </el-form-item>
        <el-form-item label="巡护点位" required>
          <el-input
            v-model="archiveForm.location"
            maxlength="50"
            placeholder="县（区）/乡镇/河段 + 具体位置"
          />
        </el-form-item>
        <el-form-item label="巡护备注">
          <el-input
            v-model="archiveForm.remark"
            type="textarea"
            :rows="2"
            maxlength="500"
            placeholder="可填写现场观察：异味、水色、周边活动等"
          />
        </el-form-item>
        <el-form-item label="识别模型">
          <el-checkbox-group v-model="archiveModes">
            <el-checkbox
              v-for="item in visionOptions"
              :key="item.mode"
              :value="item.mode"
              :disabled="!item.available"
            >
              {{ item.label }}
            </el-checkbox>
          </el-checkbox-group>
        </el-form-item>
      </el-form>
      <p class="archive-tip">
        可同时勾选多个模型：后端会按类别与检测框去重，冲突时取置信度更高者，只生成一份隐患清单。
      </p>
      <template #footer>
        <el-button @click="cancelArchive">取消</el-button>
        <el-button type="primary" :loading="archiveSubmitting" @click="submitArchive">
          提交并生成记录
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.archive-preview {
  margin-bottom: 12px;
  display: flex;
  justify-content: center;
  border-radius: 8px;
  overflow: hidden;
  background: #0f1b22;
}

.archive-preview img {
  width: 100%;
  max-height: 240px;
  object-fit: contain;
}

.archive-tip {
  margin: 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--ink-400);
}

.snapshot-item.clickable {
  cursor: pointer;
  transition: transform 0.15s ease, box-shadow 0.15s ease;
}

.snapshot-item.clickable:hover {
  transform: translateY(-2px);
  box-shadow: 0 8px 18px rgba(15, 27, 34, 0.12);
}

.snapshot-large {
  width: 100%;
  max-height: 460px;
  object-fit: contain;
  background: #0f1b22;
  border-radius: 8px;
}

.snapshot-meta {
  margin: 10px 0 0;
  font-size: 12.5px;
  color: var(--ink-400);
}

.live-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.live-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}

.control-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  padding: 14px 18px;
}

.control-sep {
  width: 1px;
  height: 24px;
  background: var(--line);
  margin: 0 4px;
}

.control-label {
  font-size: 12px;
  color: var(--ink-600);
}

.hidden-input,
.hidden-canvas {
  display: none;
}

.live-main {
  display: grid;
  grid-template-columns: 1.9fr 1fr;
  gap: 16px;
}

.video-card {
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border: 1px solid #1b3446;
  border-radius: var(--radius);
  background: #0f1b22;
}

.video-stage {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 320px;
  background: radial-gradient(circle at 50% 40%, #1b3446, #0b141a);
}

.video-el {
  display: block;
  width: 100%;
  height: auto;
}

.overlay {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
}

.video-placeholder {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  color: #9fb3c2;
  font-size: 13px;
}

.placeholder-icon {
  width: 56px;
  height: 56px;
  border: 1px solid rgba(255, 255, 255, 0.24);
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 22px;
  color: #cfe3ee;
}

.placeholder-tip {
  font-size: 11px;
  color: #6f8798;
}

.video-badge {
  position: absolute;
  top: 12px;
  left: 12px;
  padding: 4px 10px;
  border-radius: 999px;
  background: rgba(192, 57, 43, 0.88);
  color: #fff;
  font-size: 11px;
  letter-spacing: 0.5px;
}

.video-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 9px 14px;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  color: #7f97a6;
  font-size: 11px;
}

.detect-panel {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-width: 0;
}

.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.panel-title {
  font-size: 15px;
  font-weight: 600;
  color: var(--river-900);
}

.panel-meta {
  font-size: 11px;
  color: var(--ink-400);
}

.risk-reason {
  margin: 0;
  font-size: 12px;
  line-height: 1.7;
  color: var(--ink-600);
}

.target-list {
  display: flex;
  flex-direction: column;
  gap: 7px;
  min-height: 92px;
}

.target-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #fbfcfd;
  font-size: 12px;
}

.target-dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  flex: none;
}

.target-name {
  flex: 1;
  color: var(--ink-900);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.target-conf {
  font-weight: 700;
  color: var(--river-700);
  font-family: Consolas, monospace;
}

.target-area {
  width: 52px;
  text-align: right;
  color: var(--ink-400);
  font-family: Consolas, monospace;
}

.demo-note {
  margin-top: 4px;
}

.panel-error {
  margin: 0;
  font-size: 12px;
  color: var(--danger);
}

.live-bottom {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}

.alert-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.alert-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 7px 10px;
  border-left: 3px solid var(--danger);
  border-radius: 6px;
  background: #fdf7f6;
  font-size: 12px;
}

.alert-time {
  color: var(--ink-400);
  font-family: Consolas, monospace;
  font-size: 11px;
}

.alert-summary {
  color: var(--ink-900);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.snapshot-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.snapshot-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.snapshot-item {
  margin: 0;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #fff;
}

.snapshot-item img {
  display: block;
  width: 100%;
  height: 78px;
  object-fit: cover;
}

.snapshot-item figcaption {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 5px 7px;
  font-size: 10px;
  color: var(--ink-400);
}

.snapshot-text {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.snapshot-del {
  flex: none;
  padding: 0;
  border: 0;
  background: transparent;
  font-size: 10px;
  color: var(--brand, #b03a2e);
  cursor: pointer;
}

.snapshot-del:hover {
  text-decoration: underline;
}

@media (max-width: 1040px) {
  .live-main {
    grid-template-columns: 1fr;
  }

  .live-bottom {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 560px) {
  .snapshot-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .video-stage {
    min-height: 220px;
  }
}
</style>