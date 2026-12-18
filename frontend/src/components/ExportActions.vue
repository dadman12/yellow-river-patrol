<script setup lang="ts">
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { archiveLedger, ledgerDownloadUrl, regenerate, wordDownloadUrl } from '@/api/patrolApi'

const props = defineProps<{
  recordId: string
  ready: boolean
  exportStatus: string
  hasDegradation: boolean
}>()

const emit = defineEmits<{ (e: 'refresh'): void }>()

const archiving = ref(false)
const regenerating = ref(false)
const ledgerText = ref('')
const ledgerType = ref<'success' | 'info' | 'warning' | ''>('')

function triggerDownload(url: string) {
  // 浏览器原生下载，不新开窗口
  const link = document.createElement('a')
  link.href = url
  link.download = ''
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
}

function downloadWord() {
  if (!props.ready) {
    ElMessage.warning('记录处理中或工单未就绪，请稍候')
    return
  }
  triggerDownload(wordDownloadUrl(props.recordId))
}

async function writeLedger() {
  if (!props.ready) {
    ElMessage.warning('记录处理中或工单未就绪，请稍候')
    return
  }
  archiving.value = true
  ledgerText.value = ''
  try {
    const result = await archiveLedger(props.recordId)
    ledgerType.value = result.action === 'updated' ? 'info' : 'success'
    ledgerText.value =
      result.action === 'updated'
        ? `该工单已归档，本次为更新（第 ${result.row_index} 行，共 ${result.total_rows} 行）`
        : `已归档，新增一行（第 ${result.row_index} 行，共 ${result.total_rows} 行）`
    // 归档完成后立即下载台账文件，与导出 Word 的体验保持一致
    triggerDownload(ledgerDownloadUrl())
    emit('refresh')
  } catch (error) {
    ledgerType.value = 'warning'
    ledgerText.value = error instanceof Error ? error.message : '台账写入失败，请重试'
  } finally {
    archiving.value = false
  }
}

async function regenerateText() {
  regenerating.value = true
  try {
    await regenerate(props.recordId, 'all')
    ElMessage.success('文案已重新生成')
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '文案生成失败，可单独重试')
  } finally {
    regenerating.value = false
  }
}
</script>

<template>
  <div class="actions">
    <el-button type="primary" :disabled="!ready" @click="downloadWord">导出 Word 工单</el-button>
    <el-button :loading="archiving" :disabled="!ready" @click="writeLedger">写入并下载 Excel 台账</el-button>
    <el-button :loading="regenerating" plain @click="regenerateText">重新生成文案</el-button>

    <el-tag v-if="hasDegradation" type="warning" size="small" effect="plain">
      存在降级步骤，可单独重试
    </el-tag>
  </div>

  <el-alert
    v-if="ledgerText"
    :type="ledgerType || 'info'"
    :title="ledgerText"
    :closable="false"
    show-icon
    class="ledger-alert"
  />
</template>

<style scoped>
.actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.ledger-alert {
  margin-top: 12px;
}
</style>