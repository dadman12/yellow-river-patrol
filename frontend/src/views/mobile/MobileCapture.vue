<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { detectLiveFrame } from '@/api/liveApi'
import { submitPatrol } from '@/api/patrolApi'
import { getUser } from '@/auth/session'
import type { LiveFrameResult } from '@/api/types'

interface PhotoItem {
  id: string
  blob: Blob
  url: string
  label: string
}

const router = useRouter()
const user = getUser()

const inspector = ref(user?.name || '')
const location = ref('')
const remark = ref('')
const photos = ref<PhotoItem[]>([])
const latest = ref<LiveFrameResult | null>(null)
const frozen = ref(false)
const frozenUrl = ref('')
const cameraOn = ref(false)
const cameraError = ref('')
const facing = ref<'environment' | 'user'>('environment')
const submitting = ref(false)
const success = ref<{ record_id: string } | null>(null)
const errorText = ref('')
const geo = ref<{ lat: number; lng: number } | null>(null)
const geoLoading = ref(false)
const geoError = ref('')
const online = ref(navigator.onLine)
const isSecure = computed(() => window.isSecureContext)

const videoRef = ref<HTMLVideoElement | null>(null)
const canvasRef = ref<HTMLCanvasElement | null>(null)
const fileInputRef = ref<HTMLInputElement | null>(null)
const videoInputRef = ref<HTMLInputElement | null>(null)
const videoFile = ref<File | null>(null)
const videoPreviewUrl = ref('')
let stream: MediaStream | null = null

const riskType = computed<'danger' | 'warning' | 'primary' | 'success' | 'info'>(() => {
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

const canSubmit = computed(
  () => Boolean(inspector.value.trim() && location.value.trim() && photos.value.length > 0),
)

async function openCamera(): Promise<void> {
  cameraError.value = ''
  if (!navigator.mediaDevices?.getUserMedia) {
    cameraError.value = '当前环境不支持摄像头预览，请使用下方“拍照”按钮调用系统相机。'
    return
  }
  try {
    closeCamera()
    stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: facing.value, width: { ideal: 1280 }, height: { ideal: 720 } },
      audio: false,
    })
    if (videoRef.value) {
      videoRef.value.srcObject = stream
      await videoRef.value.play()
    }
    cameraOn.value = true
  } catch {
    cameraError.value =
      '无法打开摄像头：局域网 HTTP 下浏览器会限制摄像头，请使用“拍照”按钮，或通过 HTTPS / Android APK 访问。'
  }
}

function closeCamera(): void {
  if (stream) {
    stream.getTracks().forEach((track) => track.stop())
    stream = null
  }
  if (videoRef.value) {
    videoRef.value.srcObject = null
  }
  cameraOn.value = false
  frozen.value = false
  if (frozenUrl.value) {
    URL.revokeObjectURL(frozenUrl.value)
    frozenUrl.value = ''
  }
}

async function switchCamera(): Promise<void> {
  facing.value = facing.value === 'environment' ? 'user' : 'environment'
  await openCamera()
}

async function captureBlob(): Promise<Blob | null> {
  const video = videoRef.value
  const canvas = canvasRef.value
  if (!video || !canvas || !video.videoWidth) return null

  const width = 960
  const height = Math.max(1, Math.round((video.videoHeight / video.videoWidth) * width))
  canvas.width = width
  canvas.height = height
  const context = canvas.getContext('2d')
  if (!context) return null
  context.drawImage(video, 0, 0, width, height)

  return new Promise((resolve) => {
    canvas.toBlob((blob) => resolve(blob), 'image/jpeg', 0.82)
  })
}

function addPhoto(blob: Blob, label: string): void {
  if (photos.value.length >= 3) {
    ElMessage.warning('最多上传 3 张现场照片')
    return
  }
  const url = URL.createObjectURL(blob)
  photos.value.push({
    id: `photo_${Date.now()}_${Math.random().toString(16).slice(2, 7)}`,
    blob,
    url,
    label,
  })
}

async function captureToPhotos(): Promise<void> {
  const blob = await captureBlob()
  if (!blob) {
    ElMessage.warning('请先打开摄像头')
    return
  }
  addPhoto(blob, '实时抓拍')

  // 抓拍后定格画面，先确认拍到的内容，再点“继续预览”恢复实时画面
  if (videoRef.value && !videoRef.value.paused) {
    videoRef.value.pause()
  }
  if (frozenUrl.value) URL.revokeObjectURL(frozenUrl.value)
  frozenUrl.value = URL.createObjectURL(blob)
  frozen.value = true
  ElMessage.success('已抓拍并加入待上报照片')
}

function resumeCamera(): void {
  frozen.value = false
  if (frozenUrl.value) {
    URL.revokeObjectURL(frozenUrl.value)
    frozenUrl.value = ''
  }
  videoRef.value?.play().catch(() => undefined)
}

async function runDetect(): Promise<void> {
  const blob = await captureBlob()
  if (!blob) {
    ElMessage.warning('请先打开摄像头')
    return
  }
  try {
    latest.value = await detectLiveFrame(blob, Date.now() % 100000)
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : 'AI 判断失败')
  }
}

/** 把手机相机/相册图片统一压缩为 JPEG，规避 HEIC 与超大图上传失败。 */
function normalizeImage(source: Blob): Promise<Blob> {
  return new Promise((resolve) => {
    const url = URL.createObjectURL(source)
    const image = new Image()
    image.onload = () => {
      const maxWidth = 1600
      const scale = Math.min(1, maxWidth / image.naturalWidth)
      const width = Math.max(1, Math.round(image.naturalWidth * scale))
      const height = Math.max(1, Math.round(image.naturalHeight * scale))
      const canvas = document.createElement('canvas')
      canvas.width = width
      canvas.height = height
      const context = canvas.getContext('2d')
      if (!context) {
        URL.revokeObjectURL(url)
        resolve(source)
        return
      }
      context.drawImage(image, 0, 0, width, height)
      canvas.toBlob(
        (blob) => {
          URL.revokeObjectURL(url)
          resolve(blob || source)
        },
        'image/jpeg',
        0.82,
      )
    }
    image.onerror = () => {
      URL.revokeObjectURL(url)
      resolve(source)
    }
    image.src = url
  })
}

async function onPickPhotos(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files || [])
  input.value = ''

  for (const file of files) {
    if (!file.type.startsWith('image/')) {
      ElMessage.warning('请选择图片文件')
      continue
    }

    // 统一压缩为 JPEG：手机原图常见 HEIC/超大尺寸，后端只接受 JPG/PNG
    const normalized = await normalizeImage(file)
    const supported =
      normalized.type === 'image/jpeg' ||
      normalized.type === 'image/png' ||
      normalized.type === ''
    if (!supported) {
      ElMessage.warning('照片格式无法处理，请使用 JPG/PNG 或重新拍摄')
      continue
    }
    if (normalized.size > 10 * 1024 * 1024) {
      ElMessage.warning('照片超过 10MB，请重新拍摄')
      continue
    }
    addPhoto(normalized, '系统相机')
  }
}

function removePhoto(id: string): void {
  const target = photos.value.find((item) => item.id === id)
  if (target) URL.revokeObjectURL(target.url)
  photos.value = photos.value.filter((item) => item.id !== id)
}

function onPickVideo(event: Event): void {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return

  if (!file.type.startsWith('video/')) {
    ElMessage.error('请选择视频文件')
    return
  }
  if (file.size > 60 * 1024 * 1024) {
    ElMessage.error('视频不得超过 60MB')
    return
  }

  if (videoPreviewUrl.value) URL.revokeObjectURL(videoPreviewUrl.value)
  videoFile.value = file
  videoPreviewUrl.value = URL.createObjectURL(file)
  ElMessage.success('已添加现场视频')
}

function removeVideo(): void {
  if (videoPreviewUrl.value) URL.revokeObjectURL(videoPreviewUrl.value)
  videoFile.value = null
  videoPreviewUrl.value = ''
}

function locate(): void {
  geoError.value = ''

  if (!window.isSecureContext) {
    geoError.value = '定位需要 HTTPS：请使用 Cloudflare 隧道地址或安卓 App 访问'
    ElMessage.error(geoError.value)
    return
  }
  if (!navigator.geolocation) {
    geoError.value = '当前浏览器不支持定位，可手动填写巡护点位'
    ElMessage.error(geoError.value)
    return
  }

  geoLoading.value = true
  navigator.geolocation.getCurrentPosition(
    (position) => {
      geo.value = {
        lat: Number(position.coords.latitude.toFixed(6)),
        lng: Number(position.coords.longitude.toFixed(6)),
      }
      geoLoading.value = false
      ElMessage.success('定位成功')
    },
    (error) => {
      geoLoading.value = false
      const mapping: Record<number, string> = {
        1: '定位权限被拒绝：请在浏览器设置中允许定位',
        2: '无法获取位置：请检查手机系统定位是否开启',
        3: '定位超时：可稍后重试，或手动填写巡护点位',
      }
      geoError.value = mapping[error.code] || `定位失败：${error.message}`
      ElMessage.error(geoError.value)
    },
    { enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 },
  )
}

function buildRemark(): string {
  const parts: string[] = []
  if (remark.value.trim()) parts.push(remark.value.trim())
  if (geo.value) parts.push(`定位：${geo.value.lat.toFixed(6)},${geo.value.lng.toFixed(6)}`)
  parts.push('来源：移动端采集')
  return parts.join('\n')
}

async function submit(): Promise<void> {
  const missing: string[] = []
  if (!inspector.value.trim()) missing.push('巡护人')
  if (!location.value.trim()) missing.push('巡护点位')
  if (!photos.value.length) missing.push('现场照片')

  if (missing.length) {
    errorText.value = `请先补充：${missing.join('、')}`
    ElMessage.error(errorText.value)
    return
  }

  if (!navigator.onLine) {
    errorText.value = '手机当前没有网络，请连接网络后重试'
    ElMessage.error(errorText.value)
    return
  }

  submitting.value = true
  errorText.value = ''
  try {
    const files = photos.value.map(
      (photo, index) =>
        new File([photo.blob], `mobile_${Date.now()}_${index + 1}.jpg`, { type: 'image/jpeg' }),
    )
    const accepted = await submitPatrol({
      inspector: inspector.value.trim(),
      location: location.value.trim(),
      remark: buildRemark(),
      photos: files,
      video: videoFile.value,
    })

    success.value = { record_id: accepted.record_id }
    ElMessage.success('上报成功，PC 工作台已实时收到')

    photos.value.forEach((photo) => URL.revokeObjectURL(photo.url))
    photos.value = []
    removeVideo()
    latest.value = null
    location.value = ''
    remark.value = ''
  } catch (error) {
    errorText.value = error instanceof Error ? error.message : '提交失败，请重试'
  } finally {
    submitting.value = false
  }
}

function resetSuccess(): void {
  success.value = null
}

function syncOnline(): void {
  online.value = navigator.onLine
}

onMounted(() => {
  window.addEventListener('online', syncOnline)
  window.addEventListener('offline', syncOnline)
})

onBeforeUnmount(() => {
  window.removeEventListener('online', syncOnline)
  window.removeEventListener('offline', syncOnline)
  closeCamera()
  removeVideo()
  photos.value.forEach((photo) => URL.revokeObjectURL(photo.url))
})
</script>

<template>
  <div class="capture-page">
    <section class="hint-bar">
      <strong>移动采集 · 实时同步</strong>
      <span>拍摄 → AI 判断 → 上报，PC 工作台会立即收到。</span>
    </section>

    <p v-if="errorText" class="submit-error">{{ errorText }}</p>
    <p class="env-line">
      {{ isSecure ? 'HTTPS 安全连接' : '当前为 HTTP，摄像头与定位可能受限' }}
      · {{ online ? '网络已连接' : '网络已断开' }}
      · 照片 {{ photos.length }}/3
    </p>

    <section v-if="success" class="card success-card">
      <div class="success-icon">✓</div>
      <h3>上报成功</h3>
      <p class="success-id">{{ success.record_id }}</p>
      <p class="success-note">PC 端工作台已实时收到该条记录，正在进入识别与工单流程。</p>
      <div class="success-actions">
        <el-button type="primary" size="small" @click="router.push('/m/records')">查看记录</el-button>
        <el-button size="small" @click="router.push(`/m/result/${success.record_id}`)">处理结果</el-button>
        <el-button text size="small" @click="resetSuccess">继续上报</el-button>
      </div>
    </section>

    <template v-else>
      <section class="card camera-card">
        <div class="card-head">
          <span class="section-title">现场画面</span>
          <span class="camera-state">{{ cameraOn ? '摄像头已开启' : '摄像头未开启' }}</span>
        </div>

        <div class="camera-stage">
          <video ref="videoRef" v-show="cameraOn" autoplay muted playsinline class="camera-video"></video>
          <img v-if="frozen && frozenUrl" :src="frozenUrl" class="camera-freeze" alt="抓拍定格" />
          <div v-if="frozen" class="freeze-bar">
            <span>已定格抓拍画面</span>
            <el-button size="small" type="primary" @click="resumeCamera">继续预览</el-button>
          </div>
          <div v-if="!cameraOn" class="camera-placeholder">
            <div class="placeholder-icon">▷</div>
            <div>打开摄像头预览，或直接使用系统相机拍照</div>
          </div>
        </div>

        <div class="camera-actions">
          <el-button v-if="!cameraOn" type="primary" size="small" @click="openCamera">打开摄像头</el-button>
          <el-button v-else size="small" @click="closeCamera">关闭摄像头</el-button>
          <el-button size="small" :disabled="!cameraOn" @click="switchCamera">切换镜头</el-button>
          <el-button size="small" :disabled="!cameraOn" @click="runDetect">AI 判断</el-button>
          <el-button size="small" type="success" plain :disabled="!cameraOn" @click="captureToPhotos">
            抓拍上报
          </el-button>
        </div>

        <el-alert
          v-if="cameraError"
          :title="cameraError"
          type="warning"
          :closable="false"
          show-icon
          class="camera-alert"
        />

        <div v-if="latest" class="live-result">
          <div class="live-result-head">
            <span>AI 判断结果</span>
            <el-tag :type="riskType" size="small" effect="dark">{{ latest.risk_level }}风险</el-tag>
          </div>
          <div class="live-targets">
            <span v-for="(target, index) in latest.targets" :key="index" class="live-target">
              {{ target.category }} {{ (target.confidence * 100).toFixed(0) }}%
            </span>
            <span v-if="!latest.targets.length" class="live-target">未发现隐患</span>
          </div>
          <p class="live-note">{{ latest.risk_reason }}</p>
        </div>
      </section>

      <section class="card form-card">
        <div class="section-title">巡护信息</div>

        <label class="field">
          <span class="field-label">巡护人 <i>*</i></span>
          <el-input v-model="inspector" maxlength="20" placeholder="请输入巡护人" />
        </label>

        <label class="field">
          <span class="field-label">巡护点位 <i>*</i></span>
          <el-input
            v-model="location"
            maxlength="50"
            placeholder="如：平罗县渠口乡黄河右岸 K12"
          />
        </label>

        <label class="field">
          <span class="field-label">巡护备注</span>
          <el-input
            v-model="remark"
            type="textarea"
            :rows="2"
            maxlength="500"
            placeholder="现场观察：异味、水色、周边活动等（选填）"
          />
        </label>

        <div class="geo-row">
          <el-button size="small" :loading="geoLoading" @click="locate">获取定位</el-button>
          <span v-if="geo" class="geo-text">{{ geo.lat.toFixed(5) }}, {{ geo.lng.toFixed(5) }}</span>
          <span v-else class="geo-text muted">未获取定位（选填）</span>
        </div>
        <p v-if="geoError" class="geo-error">{{ geoError }}</p>
      </section>

      <section class="card photo-card">
        <div class="card-head">
          <span class="section-title">现场照片</span>
          <span class="photo-count">{{ photos.length }} / 3</span>
        </div>

        <div class="photo-grid">
          <figure v-for="photo in photos" :key="photo.id" class="photo-item">
            <img :src="photo.url" :alt="photo.label" />
            <button type="button" class="photo-remove" @click="removePhoto(photo.id)">×</button>
            <figcaption>{{ photo.label }}</figcaption>
          </figure>

          <button
            v-if="photos.length < 3"
            type="button"
            class="photo-add"
            @click="fileInputRef?.click()"
          >
            <span class="photo-add-icon">＋</span>
            <span>拍照</span>
          </button>
        </div>

        <p class="photo-tip">支持系统相机或相册，最多 3 张；抓拍按钮可直接使用当前画面。</p>
        <input
          ref="fileInputRef"
          type="file"
          accept="image/*"
          capture="environment"
          multiple
          class="hidden-input"
          @change="onPickPhotos"
        />
      </section>

      <section class="card video-card">
        <div class="card-head">
          <span class="section-title">现场短视频（选填）</span>
          <span class="photo-count">{{ videoFile ? '已添加' : '未添加' }}</span>
        </div>

        <div v-if="videoPreviewUrl" class="video-preview">
          <video :src="videoPreviewUrl" controls playsinline></video>
          <button type="button" class="video-remove" @click="removeVideo">× 移除视频</button>
        </div>

        <button v-else type="button" class="video-add" @click="videoInputRef?.click()">
          ＋ 录制或选择视频（≤60MB，建议 30 秒内）
        </button>

        <input
          ref="videoInputRef"
          type="file"
          accept="video/*"
          capture="environment"
          class="hidden-input"
          @change="onPickVideo"
        />
        <p class="photo-tip">视频会随记录保存，可在结果页播放、人工研判或 AI 抽帧分析。</p>
      </section>

      <p v-if="errorText" class="submit-error">{{ errorText }}</p>

      <el-button
        type="primary"
        size="large"
        class="submit-btn"
        :loading="submitting"

        @click="submit"
      >
        提交巡护上报
      </el-button>
      <p class="submit-tip">提交后自动进入识别、检索与工单流程，PC 工作台实时同步。</p>
    </template>

    <canvas ref="canvasRef" class="hidden-canvas"></canvas>
  </div>
</template>

<style scoped>
.capture-page {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.env-line {
  margin: -4px 0 0;
  padding: 0 2px;
  font-size: 11px;
  color: var(--ink-400);
}

.geo-error {
  margin: 4px 0 0;
  font-size: 11px;
  line-height: 1.5;
  color: var(--seal-red);
}

.hint-bar {
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 10px 12px;
  border: 1px solid rgba(200, 161, 91, 0.35);
  border-radius: 8px;
  background: #fdf8ee;
}

.hint-bar strong {
  font-size: 13px;
  color: var(--gold-700);
  letter-spacing: 1px;
}

.hint-bar span {
  font-size: 11px;
  color: var(--ink-600);
}

.card {
  padding: 14px;
  border-top-width: 2px;
}

.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.camera-state,
.photo-count {
  font-size: 11px;
  color: var(--ink-400);
}

.camera-stage {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 210px;
  margin: 4px 0 10px;
  overflow: hidden;
  border-radius: 8px;
  background: radial-gradient(circle at 50% 40%, #1b3446, #0b141a);
}

.camera-video {
  display: block;
  width: 100%;
  height: auto;
}

.camera-freeze {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: contain;
  background: #0b141a;
}

.freeze-bar {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 8px 10px;
  background: rgba(11, 20, 26, 0.78);
  color: #e9eef2;
  font-size: 12px;
}

.camera-placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 24px 16px;
  color: #9fb3c2;
  font-size: 12px;
  text-align: center;
}

.placeholder-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 48px;
  height: 48px;
  border: 1px solid rgba(255, 255, 255, 0.25);
  border-radius: 50%;
  font-size: 20px;
}

.camera-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.camera-alert {
  margin-top: 10px;
}

.live-result {
  margin-top: 10px;
  padding: 10px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #fbf7ef;
}

.live-result-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
  font-weight: 600;
  color: var(--river-900);
}

.live-targets {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 7px;
}

.live-target {
  padding: 3px 8px;
  border-radius: 999px;
  background: #fff;
  border: 1px solid rgba(200, 161, 91, 0.3);
  font-size: 11px;
  color: var(--ink-700);
}

.live-note {
  margin: 7px 0 0;
  font-size: 11px;
  line-height: 1.6;
  color: var(--ink-600);
}

.form-card {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.field-label {
  font-size: 12px;
  color: var(--ink-700);
}

.field-label i {
  color: var(--seal-red);
  font-style: normal;
}

.geo-row {
  display: flex;
  align-items: center;
  gap: 10px;
}

.geo-text {
  font-size: 11px;
  color: var(--gold-700);
  font-family: 'Consolas', monospace;
}

.photo-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 9px;
  margin: 4px 0 8px;
}

.photo-item {
  position: relative;
  margin: 0;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #fff;
}

.photo-item img {
  display: block;
  width: 100%;
  height: 92px;
  object-fit: cover;
}

.photo-item figcaption {
  padding: 4px 6px;
  font-size: 10px;
  color: var(--ink-400);
  text-align: center;
}

.photo-remove {
  position: absolute;
  top: 4px;
  right: 4px;
  width: 22px;
  height: 22px;
  border: none;
  border-radius: 50%;
  background: rgba(168, 50, 42, 0.88);
  color: #fff;
  font-size: 15px;
  line-height: 1;
}

.photo-add {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  height: 112px;
  border: 1px dashed rgba(169, 116, 63, 0.5);
  border-radius: 8px;
  background: #fdf9f1;
  color: var(--gold-700);
  font-family: inherit;
  font-size: 11px;
}

.photo-add-icon {
  font-size: 24px;
  font-weight: 300;
}

.photo-tip {
  margin: 0;
  font-size: 11px;
  color: var(--ink-400);
}

.video-add {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  min-height: 92px;
  border: 1px dashed rgba(169, 116, 63, 0.5);
  border-radius: 8px;
  background: #fdf9f1;
  color: var(--gold-700);
  font-family: inherit;
  font-size: 12px;
}

.video-preview {
  position: relative;
}

.video-preview video {
  display: block;
  width: 100%;
  max-height: 240px;
  border-radius: 8px;
  background: #0f1b22;
}

.video-remove {
  position: absolute;
  top: 8px;
  right: 8px;
  padding: 4px 9px;
  border: none;
  border-radius: 999px;
  background: rgba(168, 50, 42, 0.9);
  color: #fff;
  font-family: inherit;
  font-size: 11px;
}

.hidden-input,
.hidden-canvas {
  display: none;
}

.submit-btn {
  width: 100%;
  letter-spacing: 2px;
}

.submit-tip {
  margin: -4px 0 0;
  text-align: center;
  font-size: 11px;
  color: var(--ink-400);
}

.submit-error {
  margin: 0;
  padding: 8px 10px;
  border-radius: 6px;
  background: #fbebe7;
  color: var(--seal-red);
  font-size: 12px;
}

.success-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 26px 16px;
  text-align: center;
}

.success-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 52px;
  height: 52px;
  border-radius: 50%;
  background: #e8f3ec;
  color: var(--success);
  font-size: 26px;
  font-weight: 700;
}

.success-card h3 {
  margin: 6px 0 0;
  font-family: 'Songti SC', serif;
  font-size: 18px;
  color: var(--river-900);
}

.success-id {
  margin: 0;
  font-family: 'Consolas', monospace;
  font-size: 12px;
  color: var(--gold-700);
}

.success-note {
  margin: 4px 0 10px;
  font-size: 12px;
  line-height: 1.6;
  color: var(--ink-600);
}

.success-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 8px;
}
</style>