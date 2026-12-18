import { request } from './request'
import type { AdoptResult, ChatReply } from './types'

/** 追问：三类意图 + 需澄清引导 */
export function askQuestion(recordId: string, question: string): Promise<ChatReply> {
  return request<ChatReply>({
    url: `/patrols/${recordId}/chat`,
    method: 'POST',
    data: { question, operator: '演示用户' },
  })
}

/** 采纳重写结果（生成新版本，保留历史） */
export function adoptRewrite(recordId: string, messageId: string, target: string): Promise<AdoptResult> {
  return request<AdoptResult>({
    url: `/patrols/${recordId}/chat/adopt`,
    method: 'POST',
    data: { message_id: messageId, target, operator: '演示用户' },
  })
}

/** 对话历史（刷新页面后恢复，含可继续采纳的版本） */
export function chatHistory(recordId: string): Promise<
  Array<{
    message_id: string
    question: string
    intent: string
    answer_text: string
    adoptable_target: string | null
    adoptable_text: string | null
    adopted: number
    created_at: string
  }>
> {
  return request({ url: `/patrols/${recordId}/chat/history`, method: 'GET' })
}