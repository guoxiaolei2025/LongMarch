// 后端 API 客户端（统一封装鉴权、错误处理与响应解包）
// 约定：后端统一返回 { code, message, data }；code !== 0 视为业务错误。

import type {
  AdminBattle,
  AdminNode,
  AdminOverview,
  AdminPerson,
  AdminQuestion,
  ApiResp,
  AssetItem,
  AuthUser,
  BattleDetail,
  BattleMovie,
  Certificate,
  ConfigItem,
  ExamAdminStats,
  ExamLevel,
  ExamStats,
  GenerateQuestionResult,
  KnowledgeReview,
  KnowledgeTask,
  LevelSubmitResult,
  LintReport,
  LoginResult,
  MapNode,
  PageResult,
  PersonDetail,
  PersonItem,
  QuizQuestion,
  SiteConfig,
  SubmitResult,
  WrongItem,
} from './types'

const TOKEN_KEY = 'lm_token'
const USER_KEY = 'lm_user'
const GUEST_KEY = 'lm_guest'

// ---------------- 本地登录态 ----------------
export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY)
  } catch {
    return null
  }
}

export function setToken(token: string | null) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token)
    else localStorage.removeItem(TOKEN_KEY)
  } catch {
    /* 隐私模式忽略 */
  }
}

export function getStoredUser(): AuthUser | null {
  try {
    const raw = localStorage.getItem(USER_KEY)
    return raw ? (JSON.parse(raw) as AuthUser) : null
  } catch {
    return null
  }
}

export function setStoredUser(user: AuthUser | null) {
  try {
    if (user) localStorage.setItem(USER_KEY, JSON.stringify(user))
    else localStorage.removeItem(USER_KEY)
  } catch {
    /* 忽略 */
  }
}

/** 游客标识（未登录时用于答题记录/错题本持久化） */
export function guestId(): string {
  try {
    let id = localStorage.getItem(GUEST_KEY)
    if (!id) {
      id = `guest-${Math.random().toString(36).slice(2, 10)}${Date.now().toString(36)}`
      localStorage.setItem(GUEST_KEY, id)
    }
    return id
  } catch {
    return 'guest-anonymous'
  }
}

/** 当前答题身份：登录用户由后端用令牌判定，游客传本地标识 */
export function currentUserId(): string {
  const user = getStoredUser()
  return user ? `u${user.id}` : guestId()
}

// ---------------- 请求核心 ----------------
export class ApiError extends Error {
  status: number
  constructor(message: string, status = 0) {
    super(message)
    this.status = status
  }
}

/** 401 时清理本地登录态（供 App 订阅刷新 UI） */
let unauthorizedHandler: (() => void) | null = null
export function onUnauthorized(handler: (() => void) | null) {
  unauthorizedHandler = handler
}

async function request<T>(url: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers || {})
  const token = getToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)
  if (init.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json')

  const resp = await fetch(url, { ...init, headers })
  if (resp.status === 401) {
    setToken(null)
    setStoredUser(null)
    unauthorizedHandler?.()
    throw new ApiError(await errorDetail(resp, '登录状态已失效，请重新登录'), 401)
  }
  if (!resp.ok) throw new ApiError(await errorDetail(resp, `请求失败（HTTP ${resp.status}）`), resp.status)

  const json = (await resp.json()) as ApiResp<T>
  if (json.code !== 0) throw new ApiError(json.message || '业务处理失败', resp.status)
  return json.data
}

/** 提取后端错误原因：FastAPI 的 {"detail": ...} 优先，其次统一包装的 message，最后回退默认文案 */
async function errorDetail(resp: Response, fallback: string): Promise<string> {
  try {
    const text = await resp.text()
    if (!text) return fallback
    const body = JSON.parse(text) as { detail?: unknown; message?: string }
    const detail = body?.detail
    if (typeof detail === 'string' && detail.trim()) return detail
    // FastAPI 校验错误：detail 为 [{loc, msg, type}]
    if (Array.isArray(detail)) {
      const msgs = detail
        .map((item) => (item && typeof item === 'object' && 'msg' in item ? String((item as { msg: unknown }).msg) : ''))
        .filter(Boolean)
      if (msgs.length) return msgs.join('；')
    }
    if (typeof body?.message === 'string' && body.message.trim()) return body.message
  } catch {
    /* 非 JSON 响应，使用回退文案 */
  }
  return fallback
}

function qs(params: Record<string, unknown>): string {
  const sp = new URLSearchParams()
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') sp.set(k, String(v))
  })
  const s = sp.toString()
  return s ? `?${s}` : ''
}

const get = <T>(url: string) => request<T>(url)
const post = <T>(url: string, body?: unknown) =>
  request<T>(url, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) })
const put = <T>(url: string, body?: unknown) =>
  request<T>(url, { method: 'PUT', body: body === undefined ? undefined : JSON.stringify(body) })
const patch = <T>(url: string, body?: unknown) =>
  request<T>(url, { method: 'PATCH', body: body === undefined ? undefined : JSON.stringify(body) })
const del = <T>(url: string) => request<T>(url, { method: 'DELETE' })

// ============================================================
// 地图 / 战斗
// ============================================================
export function fetchNodes(lang: string): Promise<MapNode[]> {
  return get<MapNode[]>(`/api/map/nodes?lang=${lang}`)
}

/** 站点公开配置（站点名、页脚、证书标题、闯关通过分） */
export function fetchSiteConfig(): Promise<SiteConfig> {
  return get<SiteConfig>('/api/site/config')
}

export function fetchBattle(nodeId: number, lang: string): Promise<BattleDetail> {
  return get<BattleDetail>(`/api/battle/${nodeId}?lang=${lang}`)
}

/** 按战斗主键取详情：用于非路线战例（红二/红四/红二十五军等，地图上没有点位） */
export function fetchBattleById(battleId: number, lang: string): Promise<BattleDetail> {
  return get<BattleDetail>(`/api/battle/by-id/${battleId}?lang=${lang}`)
}

export function fetchBattleMovies(nodeId: number): Promise<{ node_id: number; movies: BattleMovie[] }> {
  return get(`/api/battle/${nodeId}/movies`)
}

export function fetchBattleImages(nodeId: number): Promise<{ node_id: number; images: any[] }> {
  return get(`/api/battle/${nodeId}/images`)
}

/** 生成/获取诗词独立音轨（P1-7），返回可直接播放的静态地址 */
export function generatePoemAudio(
  poemId: number,
  opts: { lang?: string; voice?: string } = {},
): Promise<{ poem_id: number; audio_url: string; cached: boolean }> {
  return post(`/api/battle/poem/${poemId}/audio`, { lang: opts.lang || 'zh-CN', voice: opts.voice })
}

/** 生成/获取战斗讲解音轨（整段讲解，服务端缓存） */
export function generateNarrateAudio(
  nodeId: number,
  opts: { lang?: string; voice_type?: string } = {},
): Promise<{ node_id: number; audio_url: string; cached: boolean }> {
  return post(`/api/battle/${nodeId}/narrate-audio`, {
    lang: opts.lang || 'zh-CN',
    voice_type: opts.voice_type,
  })
}

// ============================================================
// 人物
// ============================================================
export function fetchPersons(
  lang: string,
  opts: { keyword?: string; duty?: string; troop?: string; page?: number; page_size?: number } = {},
): Promise<PageResult<PersonItem>> {
  return get<PageResult<PersonItem>>(`/api/person/list${qs({ lang, ...opts })}`)
}

export function fetchPerson(personId: number, lang: string): Promise<PersonDetail> {
  return get<PersonDetail>(`/api/person/${personId}?lang=${lang}`)
}

// ============================================================
// 认证
// ============================================================
export function login(username: string, password: string): Promise<LoginResult> {
  return post<LoginResult>('/api/auth/login', { username, password })
}

export function register(
  username: string,
  password: string,
  nickname?: string,
): Promise<LoginResult> {
  return post<LoginResult>('/api/auth/register', { username, password, nickname })
}

export function fetchMe(): Promise<AuthUser> {
  return get<AuthUser>('/api/auth/me')
}

export function changePassword(oldPassword: string, newPassword: string): Promise<{ changed: boolean }> {
  return post('/api/auth/change-password', {
    old_password: oldPassword,
    new_password: newPassword,
  })
}

export function logout(): Promise<{ logged_out: boolean }> {
  return post('/api/auth/logout')
}

// ============================================================
// 答题研学（用户端）
// ============================================================
export function fetchQuestions(
  lang: string,
  opts: { battle_id?: number; level_key?: string; only_wrong?: boolean } = {},
): Promise<QuizQuestion[]> {
  return get<QuizQuestion[]>(`/api/question/list${qs({ lang, ...opts })}`)
}

export function submitAnswer(
  questionId: number,
  userAnswer: string,
  opts: { lang?: string; user_id?: string; mode?: string } = {},
): Promise<SubmitResult> {
  return post<SubmitResult>('/api/question/submit', {
    question_id: questionId,
    user_answer: userAnswer,
    user_id: opts.user_id || currentUserId(),
    lang: opts.lang || 'zh-CN',
    mode: opts.mode || 'practice',
  })
}

export function fetchLevels(lang: string, userId?: string): Promise<ExamLevel[]> {
  return get<ExamLevel[]>(`/api/question/levels${qs({ lang, user_id: userId || currentUserId() })}`)
}

export function submitLevel(
  levelKey: string,
  answers: { question_id: number; user_answer: string }[],
  opts: { lang?: string; user_id?: string; user_name?: string } = {},
): Promise<LevelSubmitResult> {
  return post<LevelSubmitResult>('/api/question/level/submit', {
    level_key: levelKey,
    answers,
    lang: opts.lang || 'zh-CN',
    user_id: opts.user_id || currentUserId(),
    user_name: opts.user_name,
  })
}

export function fetchWrongBook(
  lang: string,
  opts: { user_id?: string; page?: number; page_size?: number } = {},
): Promise<PageResult<WrongItem>> {
  return get<PageResult<WrongItem>>(
    `/api/question/wrongbook${qs({ lang, user_id: opts.user_id || currentUserId(), ...opts })}`,
  )
}

export function fetchExamStats(lang: string, userId?: string): Promise<ExamStats> {
  return get<ExamStats>(`/api/question/stats${qs({ lang, user_id: userId || currentUserId() })}`)
}

export function issueCertificate(
  userName: string,
  opts: { lang?: string; mode?: string; user_id?: string } = {},
): Promise<Certificate> {
  return post<Certificate>('/api/question/certificate', {
    user_name: userName,
    lang: opts.lang || 'zh-CN',
    mode: opts.mode || 'level',
    user_id: opts.user_id || currentUserId(),
  })
}

export function fetchMyCertificates(lang: string, userId?: string): Promise<Certificate[]> {
  return get<Certificate[]>(
    `/api/question/certificate/mine${qs({ lang, user_id: userId || currentUserId() })}`,
  )
}

// ============================================================
// 知识库（用户端）
// ============================================================
export interface KnowledgeAnswer {
  answer: string
  citations: string[]
  /** 引用中来自 raw/ 原始素材（未经人工审核）的页面；由后台 KB_CITATION_SCOPE 决定是否可能出现 */
  raw_citations?: string[]
  /** 本次检索的引用范围：wiki（仅权威层，默认）｜ wiki_raw（允许原始素材） */
  scope?: string
}

/** 注意：/api/knowledge/query 返回非包装结构 { answer, citations } */
export async function askKnowledge(question: string, lang: string): Promise<KnowledgeAnswer> {
  const token = getToken()
  const resp = await fetch('/api/knowledge/query', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ question, lang }),
  })
  if (!resp.ok) throw new ApiError(`问答请求失败（HTTP ${resp.status}）`, resp.status)
  const data = (await resp.json()) as KnowledgeAnswer & Partial<ApiResp<KnowledgeAnswer>>
  if (data && typeof (data as ApiResp<KnowledgeAnswer>).data === 'object' && (data as ApiResp<KnowledgeAnswer>).data) {
    return (data as ApiResp<KnowledgeAnswer>).data as KnowledgeAnswer
  }
  return data as KnowledgeAnswer
}

// ============================================================
// TTS
// ============================================================
export function ttsCacheStats(): Promise<{ files: number; bytes: number; max_files: number }> {
  return get('/api/tts/cache/stats')
}

export function cleanupTtsCache(maxFiles?: number): Promise<{ removed: number; kept: number; bytes_freed: number }> {
  return post('/api/tts/cache/cleanup', maxFiles ? { max_files: maxFiles } : {})
}

// ============================================================
// 管理员后台（/api/admin，需管理员令牌）
// ============================================================
export const adminApi = {
  dashboard: () => get<AdminOverview>('/api/admin/dashboard'),

  // 用户管理（A09）
  users: (opts: { keyword?: string; role?: number; page?: number; page_size?: number } = {}) =>
    get<PageResult<AuthUser>>(`/api/admin/users${qs(opts)}`),
  createUser: (body: { username: string; password: string; nickname?: string; role?: number }) =>
    post<AuthUser>('/api/admin/users', body),
  updateUser: (
    id: number,
    body: { nickname?: string; role?: number; enable?: number; password?: string },
  ) => patch<AuthUser>(`/api/admin/users/${id}`, body),
  deleteUser: (id: number) => del<{ deleted: boolean }>(`/api/admin/users/${id}`),

  // 系统配置（A09）
  config: () => get<ConfigItem[]>('/api/admin/config'),
  saveConfig: (items: ConfigItem[]) => put<{ updated: number }>('/api/admin/config', { items }),

  // 战斗节点管理（A03）
  nodes: () => get<AdminNode[]>('/api/admin/nodes'),
  createNode: (body: Partial<AdminNode> & { langs?: Record<string, unknown> }) =>
    post<AdminNode>('/api/admin/nodes', body),
  updateNode: (id: number, body: Partial<AdminNode> & { langs?: Record<string, unknown> }) =>
    put<AdminNode>(`/api/admin/nodes/${id}`, body),
  deleteNode: (id: number) => del<{ deleted: boolean }>(`/api/admin/nodes/${id}`),
  battle: (nodeId: number) => get<AdminBattle>(`/api/admin/battles/${nodeId}`),
  saveBattle: (nodeId: number, body: Partial<AdminBattle>) =>
    put<AdminBattle>(`/api/admin/battles/${nodeId}`, body),

  // 人物管理（A04）
  persons: (opts: { keyword?: string; page?: number; page_size?: number } = {}) =>
    get<PageResult<AdminPerson>>(`/api/admin/persons${qs(opts)}`),
  createPerson: (body: Partial<AdminPerson>) => post<AdminPerson>('/api/admin/persons', body),
  updatePerson: (id: number, body: Partial<AdminPerson>) =>
    put<AdminPerson>(`/api/admin/persons/${id}`, body),
  deletePerson: (id: number) => del<{ deleted: boolean }>(`/api/admin/persons/${id}`),

  // 题库管理（A05）
  questions: (
    opts: { lang?: string; keyword?: string; audit_status?: number; page?: number; page_size?: number } = {},
  ) => get<PageResult<AdminQuestion>>(`/api/admin/questions${qs(opts)}`),
  createQuestion: (body: Partial<AdminQuestion>) => post<AdminQuestion>('/api/admin/questions', body),
  updateQuestion: (id: number, body: Partial<AdminQuestion>) =>
    put<AdminQuestion>(`/api/admin/questions/${id}`, body),
  deleteQuestion: (id: number) => del<{ deleted: boolean }>(`/api/admin/questions/${id}`),
  auditQuestion: (id: number, auditStatus: number) =>
    patch<AdminQuestion>(`/api/admin/questions/${id}/audit`, { audit_status: auditStatus }),
  generateQuestions: (body: { battle_id?: number; person_id?: number; count?: number; lang?: string }) =>
    post<GenerateQuestionResult>('/api/admin/questions/generate', body),

  // 素材资源库（A06）
  assets: (
    opts: { asset_type?: number; audit_status?: number; keyword?: string; page?: number; page_size?: number } = {},
  ) => get<PageResult<AssetItem>>(`/api/admin/assets${qs(opts)}`),
  createAsset: (body: Partial<AssetItem>) => post<AssetItem>('/api/admin/assets', body),
  updateAsset: (id: number, body: Partial<AssetItem>) => put<AssetItem>(`/api/admin/assets/${id}`, body),
  auditAsset: (id: number, auditStatus: number) =>
    patch<AssetItem>(`/api/admin/assets/${id}/audit`, { audit_status: auditStatus }),
  deleteAsset: (id: number) => del<{ deleted: boolean }>(`/api/admin/assets/${id}`),
  upload: (body: {
    filename: string
    content_base64: string
    asset_type?: number
    asset_name?: string
    name_zh?: string
    name_en?: string
    desc_zh?: string
    desc_en?: string
    copyright_desc?: string
  }) => post<AssetItem>('/api/admin/upload', body),

  // 知识库管理（A07）
  tasks: (opts: { status?: number; page?: number; page_size?: number } = {}) =>
    get<PageResult<KnowledgeTask>>(`/api/admin/knowledge/tasks${qs(opts)}`),
  createTask: (body: { source_url: string; source_name?: string; title?: string; text?: string; run_ingest?: boolean }) =>
    post<{ task: KnowledgeTask; review: KnowledgeReview | null }>('/api/admin/knowledge/tasks', body),
  reviews: (opts: { status?: number; page?: number; page_size?: number } = {}) =>
    get<PageResult<KnowledgeReview>>(`/api/admin/knowledge/reviews${qs(opts)}`),
  review: (id: number) => get<KnowledgeReview>(`/api/admin/knowledge/reviews/${id}`),
  approveReview: (id: number, note?: string) =>
    post<KnowledgeReview>(`/api/admin/knowledge/reviews/${id}/approve`, { note }),
  rejectReview: (id: number, note?: string) =>
    post<KnowledgeReview>(`/api/admin/knowledge/reviews/${id}/reject`, { note }),
  lint: () => post<LintReport>('/api/admin/knowledge/lint', {}),

  // 学习数据统计（A08）
  examStats: (top = 10) => get<ExamAdminStats>(`/api/admin/stats/exam${qs({ top })}`),
}
