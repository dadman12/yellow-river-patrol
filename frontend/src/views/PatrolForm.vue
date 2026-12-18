<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import PhotoUploader from '@/components/PhotoUploader.vue'
import { submitPatrol } from '@/api/patrolApi'
import { getVisionMode } from '@/api/visionApi'
import type { VisionModeOption } from '@/api/visionApi'
import { usePatrolFormStore } from '@/stores/patrolForm'

const router = useRouter()
const store = usePatrolFormStore()

const submitting = ref(false)
const previewVisible = ref(false)
const previews = ref<string[]>([])
const visionOptions = ref<VisionModeOption[]>([])
const selectedModes = ref<string[]>([])
const videoInputRef = ref<HTMLInputElement | null>(null)

const VIDEO_SUFFIXES = ['.mp4', '.webm', '.mov', '.m4v']
const VIDEO_MAX_MB = 60

function onVideoChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  const lower = file.name.toLowerCase()
  if (!VIDEO_SUFFIXES.some((suffix) => lower.endsWith(suffix))) {
    ElMessage.warning('仅支持 MP4/WebM/MOV 格式视频')
    return
  }
  if (file.size > VIDEO_MAX_MB * 1024 * 1024) {
    ElMessage.warning(`视频不得超过 ${VIDEO_MAX_MB}MB`)
    return
  }
  store.video = file
}

function clearVideo() {
  store.video = null
}

onMounted(async () => {
  try {
    const info = await getVisionMode()
    visionOptions.value = info.options
    const matched = info.options.find((item) => item.mode === info.current && item.available)
    selectedModes.value = matched ? [matched.mode] : []
  } catch {
    visionOptions.value = []
  }
})


function validate(): string {
  const inspector = store.inspector.trim()
  const location = store.location.trim()
  if (!inspector) return '请填写巡护人'
  if (inspector.length < 2) return '巡护人长度不得少于 2 个字符'
  if (inspector.length > 20) return '巡护人长度不得超过 20 个字符'
  if (!location) return '请填写巡护点位'
  if (location.length < 2) return '巡护点位长度不得少于 2 个字符'
  if (location.length > 50) return '巡护点位长度不得超过 50 个字符'
  if (store.remark.length > 500) return '备注不得超过 500 字'
  if (!store.photos.length) return '请上传至少一张现场照片'
  if (store.photos.length > 3) return '最多上传 3 张照片'
  if (store.video && store.video.size > VIDEO_MAX_MB * 1024 * 1024) {
    return `视频不得超过 ${VIDEO_MAX_MB}MB`
  }
  return ''
}

function openPreview() {
  const error = validate()
  if (error) {
    ElMessage.warning(error)
    return
  }
  previews.value.forEach((url) => URL.revokeObjectURL(url))
  previews.value = store.photos.map((file) => URL.createObjectURL(file))
  previewVisible.value = true
}

async function submit() {
  const error = validate()
  if (error) {
    ElMessage.warning(error)
    return
  }
  submitting.value = true
  try {
    const accepted = await submitPatrol({
      inspector: store.inspector.trim(),
      location: store.location.trim(),
      remark: store.remark.trim(),
      photos: store.photos,
      video: store.video,
      visionModes: selectedModes.value,
    })
    ElMessage.success('已受理，正在处理')
    router.push(`/result/${accepted.record_id}`)
  } catch (err) {
    // 提交失败保留已填内容，失败项可单独重试（NFR-3.1）
    ElMessage.error(err instanceof Error ? err.message : '提交失败，请重试')
  } finally {
    submitting.value = false
  }
}

function resetForm() {
  store.reset()
  previews.value.forEach((url) => URL.revokeObjectURL(url))
  previews.value = []
}
</script>

<template>
  <div>
    <h2 class="page-title">巡护上报</h2>
    <p class="page-subtitle">
      填写巡护信息并上传现场照片，系统自动完成隐患识别、法规检索、风险分级与工单生成。
    </p>

    <div class="card">
      <div class="section-title">一、巡护信息</div>
      <el-form label-width="88px" label-position="left">
        <el-form-item label="巡护人" required>
          <el-input
            v-model="store.inspector"
            maxlength="20"
            show-word-limit
            placeholder="如：马建国"
          />
        </el-form-item>
        <el-form-item label="巡护点位" required>
          <el-input
            v-model="store.location"
            maxlength="50"
            show-word-limit
            placeholder="县（区）/乡镇/河段 + 具体位置，如：平罗县/渠口乡/黄河干流右岸 K12"
          />
        </el-form-item>
        <el-form-item label="巡护备注">
          <el-input
            v-model="store.remark"
            type="textarea"
            :rows="3"
            maxlength="500"
            show-word-limit
            placeholder="可填写现场观察：异味、水色、周边活动等"
          />
        </el-form-item>
      </el-form>
    </div>

    <div class="card">
      <div class="section-title">二、现场照片</div>
      <PhotoUploader v-model="store.photos" :max="3" />
      <p class="muted hint">建议拍摄隐患全貌与近景；照片用于识别与标注图预览。</p>
    </div>

    <div class="card">
      <div class="section-title">三、现场视频（可选）</div>
      <div class="video-row">
        <input
          ref="videoInputRef"
          type="file"
          accept="video/mp4,video/webm,video/quicktime,video/x-m4v"
          @change="onVideoChange"
        />
        <span v-if="store.video" class="video-name">
          {{ store.video.name }}（{{ (store.video.size / 1024 / 1024).toFixed(1) }} MB）
        </span>
        <el-button v-if="store.video" size="small" @click="clearVideo">移除视频</el-button>
      </div>
      <p class="muted hint">
        支持 MP4/WebM/MOV，单段不超过 60MB。提交后系统自动抽帧识别，视频隐患会计入风险等级、工单与建议。
      </p>
    </div>

    <div class="card">
      <div class="section-title">四、识别模型</div>
      <el-checkbox-group v-model="selectedModes">
        <el-checkbox
          v-for="item in visionOptions"
          :key="item.mode"
          :value="item.mode"
          :disabled="!item.available"
        >
          {{ item.label }}<span class="mode-note">{{ item.note }}</span>
        </el-checkbox>
      </el-checkbox-group>
      <p class="muted hint">
        可同时勾选多个模型并行分析：系统会按类别与检测框去重，冲突时取置信度更高者，只生成一份隐患清单。不勾选则使用系统当前默认方式。
      </p>
    </div>

    <div class="card">
      <div class="section-title">五、提交</div>
      <div class="submit-row">
        <el-button @click="openPreview">预览填报内容</el-button>
        <el-button :disabled="submitting" @click="resetForm">清空</el-button>
        <el-button type="primary" :loading="submitting" @click="submit">
          {{ submitting ? '处理中' : '提交巡护记录' }}
        </el-button>
      </div>
      <p class="muted">
        提交后系统自动执行六步链路：图像识别 → 隐患汇总 → 法规检索 → 风险分级 → 文案生成 → 导出准备。
      </p>
    </div>

    <el-dialog v-model="previewVisible" title="填报内容预览" width="620px">
      <div class="preview-block">
        <div><span class="label">巡护人：</span>{{ store.inspector }}</div>
        <div><span class="label">巡护点位：</span>{{ store.location }}</div>
        <div><span class="label">巡护备注：</span>{{ store.remark || '（未填写）' }}</div>
      </div>
      <div class="preview-photos">
        <img v-for="(url, index) in previews" :key="url" :src="url" :alt="`第 ${index + 1} 张`" />
      </div>
      <template #footer>
        <el-button @click="previewVisible = false">返回修改</el-button>
        <el-button type="primary" :loading="submitting" @click="submit">确认提交</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.hint {
  margin: 10px 0 0;
}
.mode-note {
  margin-left: 6px;
  font-size: 11px;
  color: #8a96a3;
}
.video-row {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  font-size: 13px;
}
.video-name {
  color: #52606d;
}
.submit-row {
  display: flex;
  gap: 12px;
  margin-bottom: 10px;
}
.preview-block {
  display: flex;
  flex-direction: column;
  gap: 8px;
  font-size: 13.5px;
  line-height: 1.7;
}
.label {
  color: #8a96a3;
}
.preview-photos {
  margin-top: 14px;
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}
.preview-photos img {
  width: 170px;
  height: 108px;
  object-fit: cover;
  border-radius: 8px;
  border: 1px solid #e3e8ee;
}
</style>