<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { fileUrl } from '@/api/fileUrl'
import type { PhotoView } from '@/api/types'

const props = defineProps<{ photos: PhotoView[] }>()

// 视频关键帧也会落成记录资产，单独在视频面板展示，这里只列现场照片
const visiblePhotos = computed(() => props.photos.filter((photo) => !photo.is_video_frame))

const activeIndex = ref(0)
const mode = ref<'original' | 'annotated'>('annotated')
const retried = ref(false)
const failed = ref(false)

const current = computed(() => visiblePhotos.value[activeIndex.value] || null)

// 优先标注图，缺失时回退原图；fileUrl 负责跨域部署（APK/局域网）时的地址前缀
const baseUrl = computed(() => {
  const photo = current.value
  if (!photo) return ''
  const url =
    mode.value === 'annotated' && photo.annotated_url ? photo.annotated_url : photo.original_url
  return fileUrl(url)
})

const displayUrl = computed(() => {
  if (!baseUrl.value) return ''
  if (!retried.value) return baseUrl.value
  // 首次失败多为浏览器缓存了旧的 404 / 占位图，加时间戳绕过缓存再试一次
  const glue = baseUrl.value.includes('?') ? '&' : '?'
  return `${baseUrl.value}${glue}retry=${Date.now()}`
})

function reset(): void {
  retried.value = false
  failed.value = false
}

function onError(): void {
  if (!retried.value) {
    retried.value = true
    return
  }
  failed.value = true
}

watch(
  () => visiblePhotos.value.length,
  () => {
    if (activeIndex.value >= visiblePhotos.value.length) activeIndex.value = 0
  },
)

watch([activeIndex, mode], reset)
</script>

<template>
  <div v-if="visiblePhotos.length">
    <div class="toolbar">
      <div class="tabs">
        <el-radio-group v-model="mode" size="small">
          <el-radio-button value="annotated">标注图</el-radio-button>
          <el-radio-button value="original">原图</el-radio-button>
        </el-radio-group>
      </div>
      <div v-if="visiblePhotos.length > 1" class="thumbs">
        <button
          v-for="(photo, index) in visiblePhotos"
          :key="photo.photo_id"
          class="thumb"
          :class="{ active: index === activeIndex }"
          @click="activeIndex = index"
        >
          第 {{ photo.seq }} 张
        </button>
      </div>
    </div>

    <div class="stage">
      <img
        v-if="displayUrl && !failed"
        :src="displayUrl"
        :alt="`第 ${current?.seq} 张现场照片`"
        @error="onError"
      />
      <div v-else-if="failed" class="empty">
        照片加载失败，请确认后端服务已启动后刷新页面
      </div>
      <div v-else class="empty">该照片暂无标注图，请查看原图</div>
    </div>

    <p v-if="current?.parse_status === 'failed'" class="warn">
      第 {{ current.seq }} 张照片解析失败：{{ current.parse_note || '图片损坏' }}
    </p>
  </div>
  <el-empty v-else description="暂无现场照片" :image-size="60" />
</template>

<style scoped>
.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}
.thumbs {
  display: flex;
  gap: 6px;
}
.thumb {
  border: 1px solid #d7e0e7;
  background: #fff;
  border-radius: 999px;
  font-size: 12px;
  padding: 3px 12px;
  cursor: pointer;
  color: #52606d;
}
.thumb.active {
  border-color: #2f7f9e;
  color: #1c4a63;
  background: #eef7fa;
}
.stage {
  background: #0f1b22;
  border-radius: 10px;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 240px;
}
.stage img {
  width: 100%;
  max-height: 460px;
  object-fit: contain;
  display: block;
}
.empty {
  color: #8a96a3;
  font-size: 13px;
  padding: 40px;
}
.warn {
  margin: 8px 0 0;
  font-size: 12px;
  color: #b9770e;
}
</style>