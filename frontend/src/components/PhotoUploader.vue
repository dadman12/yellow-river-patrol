<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'

const props = defineProps<{ modelValue: File[]; max?: number }>()
const emit = defineEmits<{ (e: 'update:modelValue', files: File[]): void }>()

interface PreviewItem {
  file: File
  url: string
}

const previews = ref<PreviewItem[]>([])
const inputRef = ref<HTMLInputElement | null>(null)

const MAX_COUNT = props.max ?? 3
const MAX_SIZE = 10 * 1024 * 1024
const ACCEPT = ['image/jpeg', 'image/png', 'image/jpg']

function releaseAll() {
  previews.value.forEach((item) => URL.revokeObjectURL(item.url))
  previews.value = []
}

function sync(files: File[]) {
  releaseAll()
  previews.value = files.map((file) => ({ file, url: URL.createObjectURL(file) }))
}

watch(
  () => props.modelValue,
  (files) => sync(files),
  { immediate: true },
)

function pick() {
  inputRef.value?.click()
}

function onSelect(event: Event) {
  const input = event.target as HTMLInputElement
  const selected = Array.from(input.files || [])
  input.value = ''
  if (!selected.length) return

  const files = [...props.modelValue]
  for (const file of selected) {
    if (files.length >= MAX_COUNT) {
      ElMessage.warning('最多上传 3 张照片')
      break
    }
    if (!ACCEPT.includes(file.type)) {
      ElMessage.warning('仅支持 JPG/PNG 格式照片')
      continue
    }
    if (file.size > MAX_SIZE) {
      ElMessage.warning('单张照片不得超过 10MB')
      continue
    }
    files.push(file)
  }
  emit('update:modelValue', files)
}

function remove(index: number) {
  const files = [...props.modelValue]
  files.splice(index, 1)
  emit('update:modelValue', files)
}

onBeforeUnmount(releaseAll)
</script>

<template>
  <div class="uploader">
    <input ref="inputRef" type="file" accept=".jpg,.jpeg,.png" multiple hidden @change="onSelect" />

    <div class="drop-zone" @click="pick">
      <div class="plus">＋</div>
      <p>点击选择现场照片</p>
      <span>支持 JPG/PNG，单张 ≤10MB，最多 {{ MAX_COUNT }} 张</span>
    </div>

    <div v-if="previews.length" class="preview-list">
      <div v-for="(item, index) in previews" :key="item.url" class="preview-item">
        <img :src="item.url" :alt="item.file.name" />
        <div class="meta">
          <span class="seq">第 {{ index + 1 }} 张</span>
          <span class="name" :title="item.file.name">{{ item.file.name }}</span>
          <span class="size">{{ (item.file.size / 1024 / 1024).toFixed(1) }} MB</span>
        </div>
        <el-button link type="danger" size="small" @click.stop="remove(index)">移除</el-button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.drop-zone {
  border: 1.5px dashed #c3d2dc;
  border-radius: 10px;
  background: #f7fafc;
  text-align: center;
  padding: 26px 16px;
  cursor: pointer;
  transition: all 0.2s;
}
.drop-zone:hover {
  border-color: #2f7f9e;
  background: #eff7fa;
}
.plus {
  font-size: 26px;
  color: #2f7f9e;
  line-height: 1;
}
.drop-zone p {
  margin: 8px 0 4px;
  font-size: 14px;
  color: #1f2933;
}
.drop-zone span {
  font-size: 12px;
  color: #8a96a3;
}
.preview-list {
  margin-top: 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.preview-item {
  display: flex;
  align-items: center;
  gap: 12px;
  border: 1px solid #e3e8ee;
  border-radius: 10px;
  padding: 8px 10px;
}
.preview-item img {
  width: 96px;
  height: 60px;
  object-fit: cover;
  border-radius: 6px;
  background: #eef2f6;
}
.meta {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.seq {
  font-size: 12px;
  color: #2f7f9e;
  font-weight: 600;
}
.name {
  font-size: 13px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.size {
  font-size: 11px;
  color: #8a96a3;
}
</style>