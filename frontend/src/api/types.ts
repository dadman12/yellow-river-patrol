// 与后端 schemas 一一对应的前端类型定义（只增不改，未知枚举降级显示）

export type RiskLevel = '高' | '中' | '低' | '无'
export type RecordStatus = '待处理' | '处理中' | '已完成' | '部分完成' | '失败'
export type ClauseStatus = 'hit' | 'miss' | 'degraded'
export type HazardStatus = '正式隐患' | '疑似隐患'
export type StepStatus = 'pending' | 'running' | 'success' | 'degraded' | 'failed'

export interface ApiResponse<T> {
  code: string
  message: string
  data: T
  trace_id: string
}

export interface PatrolAccepted {
  record_id: string
  status: string
  photo_count: number
  progress_url: string
  detail_url: string
}

export interface PatrolSummary {
  record_id: string
  work_order_no?: string
  patrol_time: string
  inspector: string
  location: string
  risk_level?: RiskLevel
  status: RecordStatus
  hazard_categories: string[]
  degraded_steps: string[]
}

export interface PhotoView {
  photo_id: string
  seq: number
  original_url: string
  annotated_url: string
  parse_status: string
  parse_note?: string
  is_video_frame?: boolean
}

export interface VideoTargetSummary {
  category: string
  confidence: number
  area_ratio?: number
}

export interface VideoFrameView {
  index?: number
  second: number
  targets: VideoTargetSummary[]
  parse_status?: string
  parse_note?: string
  photo_seq?: number | null
}

export interface VideoAnalysisView {
  status?: 'done' | 'partial' | 'failed' | 'running' | string
  provider?: string
  frames?: VideoFrameView[]
  failed_frames?: Array<{ index: number; second: number; reason: string }>
  analyzed_frames?: number
  elapsed_ms?: number
  summary?: {
    categories?: string[]
    risk_level?: string
    rule_text?: string
    hazard_count?: number
  }
  manual_review?: {
    conclusion: string
    operator: string
    reviewed_at: string
  }
  retry_failed?: boolean
  retry_failed_reason?: string
  demo_note?: string
}

export interface VideoView {
  video_id: string
  file_name: string
  video_url: string
  size_bytes?: number
  duration_seconds?: number
  analysis?: VideoAnalysisView
}

export interface HazardView {
  hazard_id: string
  category: string
  confidence: number
  photo_id: string
  photo_seq: number
  position_desc: string
  target_count: number
  area_ratio: number
  hazard_status: HazardStatus
}

export interface ClauseView {
  clause_no: string
  law_name: string
  text: string
  match_note: string
  score: number
  verified: boolean
}

export interface ManualAdjustView {
  operator: string
  reason: string
  adjusted_at: string
}

export interface RiskView {
  level: RiskLevel
  system_level: RiskLevel
  effective_level: RiskLevel
  source: string
  rule_text: string
  decided_at: string
  needs_review: boolean
  manual_adjust: ManualAdjustView | null
  adjustments?: ManualAdjustView[]
}

export interface WorkOrderView {
  work_order_no: string
  current_version: number
  version_count: number
  generated_at: string
  export_ready: boolean
  missing_elements: string[]
}

export interface BriefingView {
  text: string
  char_count: number
  version: number
}

export interface StepView {
  seq: number
  name: string
  status: StepStatus
  duration_ms: number
  summary?: string
}

export interface PatrolDetail {
  record_id: string
  status: RecordStatus
  patrol: {
    inspector: string
    location: string
    patrol_time: string
    remark: string
  }
  photos: PhotoView[]
  videos: VideoView[]
  hazards: HazardView[]
  suspects: HazardView[]
  risk: RiskView | null
  clauses: ClauseView[]
  clause_status: ClauseStatus
  suggestions: Array<{ text: string; level?: string; responsible?: string; deadline?: string }>
  work_order: WorkOrderView | null
  briefing: BriefingView | null
  steps: StepView[]
  degradations: Array<{ step: string; reason: string; retryable: boolean }>
  export_status: string
  failure_reason?: string
}

export interface LedgerResult {
  action: 'created' | 'updated'
  row_index: number
  ledger_path: string
  total_rows: number
  photo_missing: boolean
}

export interface ChatReply {
  message_id: string
  intent: string
  answer_text: string
  char_count: number
  adoptable: { target: string; preview: string; text: string } | null
  clause_refs: Array<{ clause_no: string; verified: boolean }>
  source_note: string
}

export interface AdoptResult {
  target: string
  current_version: number
  version_count: number
  previous_version: number
  work_order_no?: string
}

export interface MetaInfo {
  demo_mode: boolean
  demo_notice: string
  categories: string[]
  risk_levels: RiskLevel[]
  capabilities: {
    vision: { ready: boolean; provider: string; threshold: number; mode: string }
    knowledge: { ready: boolean; clauses: number; collection: string; mode: string }
    composer: { mode: string }
  }
}

export interface StepEvent {
  seq: number
  name: string
  status: StepStatus
  duration_ms: number
  summary: string
}
// ---------------- 演示登录 ----------------
export interface LoginUser {
  username: string
  name: string
  role: string
}

export interface LoginResult {
  token: string
  user: LoginUser
  expires_in: number
}

// ---------------- 实况视频检测 ----------------
export interface LiveTarget {
  class_id: number
  category: string
  confidence: number
  bbox: number[]
  area_ratio: number
}

export interface LiveFrameResult {
  success: boolean
  provider: string
  frame_seq: number
  width: number
  height: number
  targets: LiveTarget[]
  target_count: number
  risk_level: RiskLevel
  risk_reason: string
  needs_review: boolean
  hazard_flag: string
  elapsed_ms: number
  parse_note: string
  demo_note: string
}