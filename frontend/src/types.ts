// 全站类型定义。与后端 FastAPI 响应结构一一对应（统一包装 { code, message, data }）。

export interface ApiResp<T> {
  code: number
  message: string
  data: T
}

export interface PageResult<T> {
  list: T[]
  total: number
}

// ---------------- 地图 / 战斗 ----------------
export interface MapNode {
  id: number
  node_type: number // 1起点 2战斗 3终点
  node_sort: number
  longitude: number
  latitude: number
  icon_key: string | null
  name: string | null
  brief: string | null
}

export interface Poem {
  id: number
  title: string
  content: string
  note: string | null
  audio_url: string | null // 预生成诗词音轨（P1-7），为空时前端回退即时 TTS
}

export interface BattleImage {
  id: number
  url: string
  name: string | null
  desc: string | null
  copyright: string | null
}

export interface BattleMovie {
  id: number
  title: string
  desc: string | null
  url: string
  poster: string | null
  subtitle_zh_url: string | null
  subtitle_en_url: string | null
}

export interface RelatedPerson {
  id: number
  name: string
  duty: string | null
  troop: string | null
}

export interface BattleDetail {
  id: number
  node_id: number
  enemy_troop_num: string | null
  our_troop_num: string | null
  enemy_equipment: string | null
  our_equipment: string | null
  battle_start_date: string | null
  battle_end_date: string | null
  story_summary: string | null
  battle_process: string | null
  battle_significance: string | null
  poems: Poem[]
  images: BattleImage[]
  movies: BattleMovie[]
  related_persons: RelatedPerson[]
}

// ---------------- 人物 ----------------
export interface PersonItem {
  id: number
  name: string
  avatar_url: string | null
  duty: string | null
  troop: string | null
  birth_date: string | null
  /** 籍贯（列表接口已返回，供搜索按籍贯检索） */
  native_place: string | null
}

export interface PersonDetail extends PersonItem {
  life_brief: string | null
  march_story: string | null
  history_evaluation: string | null
  battles?: { id: number; node_id: number | null; name: string | null }[] // node_id 为空 = 非路线战例
}

// ---------------- 认证 ----------------
export interface AuthUser {
  id: number
  username: string
  nickname: string | null
  role: number // 1管理员 2讲师 3研学学习者
  /** 后端返回的角色名（固定中文）。展示请用 src/labels.ts 的 roleLabel(role, lang)，勿直接渲染本字段 */
  role_name: string
  enable: number
  last_login_at: string | null
}

export interface LoginResult {
  token: string
  token_type: string
  expires_in: number
  user: AuthUser
}

// ---------------- 答题研学 ----------------
export interface QuizOption {
  key: string
  text: string
}

export interface QuizQuestion {
  id: number
  question_type: number // 1单选 2多选 3判断
  difficulty: number
  battle_id: number | null
  title: string
  options: QuizOption[]
}

export interface SubmitResult {
  question_id: number
  is_right: boolean
  correct_keys: string[]
  explain: string | null
  user_answer: string | null
}

export interface ExamLevel {
  key: string
  sort: number
  node_id: number | null
  battle_id: number | null
  title_zh: string
  title_en: string
  question_count: number
  status: number // 0未解锁 1已解锁 2已通关
  unlocked: boolean
  best_score: number
  total: number
}

export interface Certificate {
  id: number
  cert_no: string
  user_name: string | null
  lang_code: string
  mode: string
  total_score: number
  total_questions: number
  accuracy: number | null
  levels_passed: number
  issued_at: string | null
}

export interface LevelSubmitResult {
  level_key: string
  right: number
  total: number
  score: number
  pass_score: number
  passed: boolean
  unlocked_next: string | null
  next_level_key: string | null
  all_passed: boolean
  certificate: Certificate | null
}

export interface WrongItem {
  question_id: number
  title: string
  question_type: number
  battle_id: number | null
  options: QuizOption[]
  user_answer: string | null
  correct_keys: string[]
  explain: string | null
  wrong_count: number
}

export interface ExamStats {
  answered: number
  right: number
  wrong: number
  accuracy: number
  wrong_count: number
  by_type: { question_type: number; answered: number; right: number }[]
  recent: { question_id: number; title: string; is_right: number | null; create_time: string }[]
}

// ---------------- 管理员后台 ----------------
export interface AdminOverview {
  nodes: number
  battles: number
  persons: number
  questions: number
  pending_questions: number
  assets: number
  pending_assets: number
  reviews: number
  pending_reviews: number
  crawl_tasks: number
  exam_attempts: number
  certificates: number
  users: number
}

export interface AdminNode {
  id: number
  node_type: number
  node_sort: number
  longitude: number
  latitude: number
  icon_key: string | null
  enable: number
  name_zh: string | null
  name_en: string | null
  brief_zh: string | null
  brief_en: string | null
}

export interface AdminBattleLang {
  story_summary: string
  battle_process: string
  battle_significance: string
}

export interface AdminBattle {
  node_id: number
  enemy_troop_num: string | null
  our_troop_num: string | null
  enemy_equipment: string | null
  our_equipment: string | null
  battle_start_date: string | null
  battle_end_date: string | null
  enable: number
  langs: Record<string, AdminBattleLang>
}

export interface AdminPerson {
  id: number
  avatar_url: string | null
  birth_date: string | null
  native_place: string | null
  duty: string | null
  troop: string | null
  enable: number
  name_zh: string | null
  name_en: string | null
  life_brief_zh: string | null
  life_brief_en: string | null
  march_story_zh: string | null
  march_story_en: string | null
  history_evaluation_zh: string | null
  history_evaluation_en: string | null
}

export interface AdminQuestion {
  id: number
  question_type: number
  battle_id: number | null
  person_id: number | null
  difficulty: number
  audit_status: number
  title_zh: string
  title_en: string | null
  explain_zh: string | null
  explain_en: string | null
  options_zh: { key: string; text: string; is_correct: number }[]
  options_en: { key: string; text: string; is_correct: number }[]
}

export interface AssetItem {
  id: number
  asset_type: number // 1图片 2音频 3视频
  asset_url: string
  asset_name: string | null
  name_zh: string | null
  name_en: string | null
  desc_zh: string | null
  desc_en: string | null
  subtitle_zh_url: string | null
  subtitle_en_url: string | null
  copyright_desc: string | null
  audit_status: number
  file_size: number | null
  duration: number | null
  created_at: string | null
}

export interface KnowledgeTask {
  id: number
  source_url: string
  source_name: string | null
  task_status: number
  conflict_alert: number
  crawl_result: string | null
  created_at: string | null
}

export interface KnowledgeReview {
  id: number
  task_id: number | null
  source_url: string | null
  source_name: string | null
  title: string | null
  summary: string | null
  diff_text?: string | null
  pending_dir: string | null
  page_count: number
  status: number // 0待审核 1已通过 2已驳回
  reviewer: string | null
  review_note: string | null
  reviewed_at: string | null
  created_at: string | null
}

export interface LintIssue {
  level: 'error' | 'warning' | 'info'
  kind: string
  page: string
  detail: string
  suggestion?: string
}

export interface LintReport {
  checked_at: string
  page_count: number
  issues: LintIssue[]
  llm_analysis: string | null
  summary: { error: number; warning: number; info: number }
}

export interface ExamAdminStats {
  attempts: number
  users: number
  questions: number
  accuracy: number
  high_frequency_wrong: {
    question_id: number
    title: string
    wrong_count: number
    answered: number
  }[]
  by_type: { question_type: number; answered: number; right: number }[]
}

export interface ConfigItem {
  cfg_key: string
  cfg_value: string | null
  remark: string | null
}

export interface SiteConfig {
  name_zh: string
  name_en: string
  footer_zh: string
  footer_en: string
  pass_score: number
  cert_title_zh: string
  cert_title_en: string
}

export interface GenerateQuestionResult {
  items: Omit<AdminQuestion, 'id' | 'audit_status'>[]
  note: string
}
