<script setup lang="ts">
import { nextTick, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { adoptRewrite, askQuestion, chatHistory } from '@/api/chatApi'
import type { ChatReply } from '@/api/types'

const props = defineProps<{ recordId: string }>()
const emit = defineEmits<{ (e: 'adopted'): void }>()

interface Bubble {
  role: 'user' | 'assistant'
  text: string
  reply?: ChatReply
  adopted?: boolean
}

interface HistoryRow {
  message_id: string
  question: string
  intent: string
  answer_text: string
  adoptable_target: string | null
  adoptable_text: string | null
  adopted: number
  created_at: string
}

const input = ref('')
const sending = ref(false)
const adopting = ref(false)
const bubbles = ref<Bubble[]>([])
const listRef = ref<HTMLElement | null>(null)
const historyLoaded = ref(false)

const QUICK = [
  '帮我精简一下简报',
  '整改意见写得更具体些',
  '给整改意见补充责任主体和时限',
  '这类隐患一般怎么处置',
]

const CLARIFY_TEXT = '您是想精简简报、重写整改意见，还是查询处置流程？'

async function scrollToBottom() {
  await nextTick()
  if (listRef.value) listRef.value.scrollTop = listRef.value.scrollHeight
}

function buildHistoryReply(row: HistoryRow): ChatReply {
  const adoptable = row.adoptable_target
    ? {
        target: row.adoptable_target,
        preview: row.adoptable_text || '',
        text: row.adoptable_text || '',
      }
    : null
  return {
    message_id: row.message_id,
    intent: row.intent,
    answer_text: row.answer_text,
    char_count: row.answer_text ? row.answer_text.length : 0,
    adoptable,
    clause_refs: [],
    source_note: '（历史对话）',
  }
}

async function restoreHistory() {
  if (historyLoaded.value) return
  historyLoaded.value = true
  try {
    const rows = await chatHistory(props.recordId)
    for (const row of rows) {
      bubbles.value.push({ role: 'user', text: row.question })
      const reply = buildHistoryReply(row)
      bubbles.value.push({
        role: 'assistant',
        text: row.answer_text || (row.intent === '需澄清' ? CLARIFY_TEXT : '（该轮未生成回答）'),
        reply,
        adopted: !!row.adopted,
      })
    }
    await scrollToBottom()
  } catch {
    // 历史恢复失败不影响继续提问
  }
}

onMounted(restoreHistory)

async function send(question?: string) {
  const text = (question ?? input.value).trim()
  if (!text) {
    ElMessage.warning('请输入追问内容')
    return
  }
  if (text.length > 200) {
    ElMessage.warning('追问内容不得超过 200 个字符')
    return
  }
  bubbles.value.push({ role: 'user', text })
  input.value = ''
  sending.value = true
  await scrollToBottom()
  try {
    const reply = await askQuestion(props.recordId, text)
    bubbles.value.push({ role: 'assistant', text: reply.answer_text || reply.intent, reply })
    if (reply.intent === '需澄清') {
      bubbles.value[bubbles.value.length - 1].text = CLARIFY_TEXT
    }
  } catch (error) {
    bubbles.value.push({
      role: 'assistant',
      text: error instanceof Error ? error.message : '暂时无法回答，请稍后重试',
    })
  } finally {
    sending.value = false
    await scrollToBottom()
  }
}

async function adopt(bubble: Bubble) {
  if (!bubble.reply?.adoptable) return
  adopting.value = true
  try {
    const target = bubble.reply.adoptable.target
    const result = await adoptRewrite(props.recordId, bubble.reply.message_id, target)
    bubble.adopted = true
    ElMessage.success(`已采纳，当前版本 ${result.current_version}；上方内容已刷新`)
    emit('adopted')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '采纳失败，请重试')
  } finally {
    adopting.value = false
  }
}
</script>

<template>
  <div class="chat">
    <div class="quick">
      <el-button v-for="item in QUICK" :key="item" size="small" round plain @click="send(item)">
        {{ item }}
      </el-button>
    </div>

    <div ref="listRef" class="bubbles">
      <div v-if="!bubbles.length" class="placeholder">
        可直接说：“把第一条整改建议改成3天内完成”“简报控制在120字以内”“这条隐患引用了哪条法规”。
        回答仅基于当前巡护记录，点“采纳该版本”后才会写入新版本。
      </div>
      <div v-for="(bubble, index) in bubbles" :key="index" class="bubble" :class="bubble.role">
        <div class="content">
          {{ bubble.text }}
          <div v-if="bubble.role === 'assistant' && bubble.reply?.clause_refs?.length" class="refs">
            引用条款：
            <el-tag
              v-for="ref in bubble.reply.clause_refs"
              :key="ref.clause_no"
              size="small"
              type="success"
            >
              {{ ref.clause_no }}{{ ref.verified ? '（已校验）' : '' }}
            </el-tag>
          </div>
          <div v-if="bubble.reply?.source_note" class="note">{{ bubble.reply.source_note }}</div>
        </div>

        <div v-if="bubble.reply?.adoptable" class="adopt-card">
          <div class="adopt-title">待采纳：{{ bubble.reply.adoptable.target === 'briefing' ? '简报' : '整改意见' }}</div>
          <p>{{ bubble.reply.adoptable.preview }}</p>
          <el-button
            size="small"
            type="primary"
            plain
            :loading="adopting"
            :disabled="bubble.adopted"
            @click="adopt(bubble)"
          >
            {{ bubble.adopted ? '已采纳' : '采纳该版本' }}
          </el-button>
        </div>
      </div>
      <div v-if="sending" class="bubble assistant"><div class="content">正在思考…</div></div>
    </div>

    <div class="input-row">
      <el-input
        v-model="input"
        maxlength="200"
        show-word-limit
        placeholder="例如：把第一条整改建议改成3天内完成"
        @keyup.enter="send()"
      />
      <el-button type="primary" :loading="sending" @click="send()">发送</el-button>
    </div>
    <p class="tip">回答由 DeepSeek 基于当前巡护记录生成；跨记录提问请先切换到对应记录。</p>
  </div>
</template>

<style scoped>
.quick {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}
.bubbles {
  max-height: 320px;
  overflow-y: auto;
  background: #f7fafc;
  border-radius: 10px;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.placeholder {
  color: #8a96a3;
  font-size: 12.5px;
  line-height: 1.7;
  text-align: center;
  padding: 24px 12px;
}
.bubble {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.bubble.user {
  align-items: flex-end;
}
.bubble.assistant {
  align-items: flex-start;
}
.content {
  max-width: 82%;
  background: #fff;
  border: 1px solid #e3e8ee;
  border-radius: 10px;
  padding: 9px 12px;
  font-size: 13px;
  line-height: 1.75;
  white-space: pre-wrap;
}
.bubble.user .content {
  background: #1c4a63;
  color: #fff;
  border-color: #1c4a63;
}
.refs {
  margin-top: 6px;
  font-size: 12px;
  color: #52606d;
}
.note {
  margin-top: 4px;
  font-size: 11.5px;
  color: #8a96a3;
}
.adopt-card {
  width: 82%;
  border: 1px dashed #c8a15b;
  background: #fdf9f0;
  border-radius: 10px;
  padding: 10px 12px;
}
.adopt-title {
  font-size: 12px;
  font-weight: 600;
  color: #8a6b2f;
  margin-bottom: 4px;
}
.adopt-card p {
  margin: 0 0 8px;
  font-size: 12.5px;
  line-height: 1.7;
  color: #52606d;
  max-height: 160px;
  overflow-y: auto;
  white-space: pre-wrap;
}
.input-row {
  display: flex;
  gap: 10px;
  margin-top: 12px;
}
.tip {
  margin: 8px 0 0;
  font-size: 11.5px;
  color: #8a96a3;
}
</style>