// 后台公共组件与文案助手（所有子页签共用，避免重复实现三态 / 分页 / 弹窗）
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { ApiError } from '../../api'
import type { PageResult } from '../../types'

export type Lang = 'zh-CN' | 'en-US'

/** 后台页签标识（A02~A09） */
export type TabKey =
  | 'dashboard'
  | 'nodes'
  | 'persons'
  | 'questions'
  | 'assets'
  | 'knowledge'
  | 'stats'
  | 'settings'

/** 中英双语取词 */
export function tt(lang: Lang, zh: string, en: string): string {
  return lang === 'zh-CN' ? zh : en
}

/**
 * 把异常翻译成用户可读提示。
 * 注意：api.ts 在 HTTP 非 2xx 时会丢掉后端 detail（FastAPI 返回 {detail}），
 * 因此这里按状态码给出兜底文案。
 */
export function errText(err: unknown, lang: Lang): string {
  if (err instanceof ApiError) {
    switch (err.status) {
      case 400:
      case 422:
        return tt(
          lang,
          '提交内容不合法，请检查必填项与格式',
          'Invalid submission: please check required fields and formats.',
        )
      case 401:
        return tt(
          lang,
          '账号或密码错误（或登录状态已失效，请重新登录）',
          'Incorrect credentials, or the session expired. Please sign in again.',
        )
      case 403:
        return tt(
          lang,
          '没有操作权限：账号可能已停用，或角色权限不足',
          'Permission denied: the account may be disabled or lacks the required role.',
        )
      case 404:
        return tt(lang, '目标数据不存在或已被删除', 'The target record does not exist or was removed.')
      case 409:
        return tt(lang, '数据冲突：账号或名称已存在', 'Conflict: the account or name already exists.')
    }
    if (err.status >= 500) return tt(lang, '服务端异常，请稍后重试', 'Server error, please retry later.')
    return err.message || tt(lang, '请求失败', 'Request failed')
  }
  if (err instanceof Error && err.message) return err.message
  return tt(lang, '未知错误', 'Unknown error')
}

/** ISO 时间 → 可读文本 */
export function fmtTime(value: string | null | undefined): string {
  if (!value) return '—'
  return value.replace('T', ' ').slice(0, 19)
}

// ---------------- 枚举文案 ----------------
export function nodeTypeLabel(v: number, lang: Lang): string {
  if (v === 1) return tt(lang, '起点', 'Start')
  if (v === 2) return tt(lang, '战斗', 'Battle')
  if (v === 3) return tt(lang, '终点', 'End')
  return `#${v}`
}

export function questionTypeLabel(v: number, lang: Lang): string {
  if (v === 1) return tt(lang, '单选', 'Single choice')
  if (v === 2) return tt(lang, '多选', 'Multiple choice')
  if (v === 3) return tt(lang, '判断', 'True / False')
  return `#${v}`
}

export function difficultyLabel(v: number, lang: Lang): string {
  if (v === 1) return tt(lang, '简单', 'Easy')
  if (v === 2) return tt(lang, '中等', 'Medium')
  if (v === 3) return tt(lang, '困难', 'Hard')
  return `#${v}`
}

export function assetTypeLabel(v: number, lang: Lang): string {
  if (v === 1) return tt(lang, '图片', 'Image')
  if (v === 2) return tt(lang, '音频', 'Audio')
  if (v === 3) return tt(lang, '视频', 'Video')
  return `#${v}`
}

export function auditStatusLabel(v: number, lang: Lang): string {
  if (v === 1) return tt(lang, '已通过', 'Approved')
  if (v === 2) return tt(lang, '已驳回', 'Rejected')
  return tt(lang, '待审核', 'Pending')
}

/** 角色文案：统一取自 src/labels.ts，避免各处重复定义（后端 role_name 固定中文，英文界面不能用） */
export { roleLabel } from '../../labels'

export function enableLabel(v: number, lang: Lang): string {
  return v === 1 ? tt(lang, '启用', 'Enabled') : tt(lang, '停用', 'Disabled')
}

/** 审核状态徽标 */
export function AuditBadge({ value, lang }: { value: number; lang: Lang }) {
  const cls = value === 1 ? 'ok' : value === 2 ? 'bad' : 'pending'
  return <span className={`badge ${cls}`}>{auditStatusLabel(value, lang)}</span>
}

/** 启用 / 停用徽标 */
export function EnableBadge({ value, lang }: { value: number; lang: Lang }) {
  return <span className={`badge ${value === 1 ? 'ok' : 'mute'}`}>{enableLabel(value, lang)}</span>
}

// ---------------- 三态组件 ----------------
export function TipBar({
  kind = 'error',
  text,
  onClose,
}: {
  kind?: 'error' | 'ok' | 'warn' | 'info'
  text: string
  onClose: () => void
}) {
  if (!text) return null
  return (
    <div className={`admin-tip ${kind}`} role={kind === 'error' ? 'alert' : undefined}>
      <span>{text}</span>
      <button className="admin-tip-x" type="button" onClick={onClose} aria-label="close">
        ×
      </button>
    </div>
  )
}

export function Loading({ lang, text }: { lang: Lang; text?: string }) {
  return (
    <div className="admin-loading">
      <span className="dot" />
      <span>{text || tt(lang, '加载中…', 'Loading…')}</span>
    </div>
  )
}

export function Empty({ lang, text }: { lang: Lang; text?: string }) {
  return (
    <div className="admin-empty">
      <span>📭</span>
      <span>{text || tt(lang, '暂无数据', 'No data')}</span>
    </div>
  )
}

export function Pager({
  page,
  pageSize,
  total,
  onPage,
  lang,
}: {
  page: number
  pageSize: number
  total: number
  onPage: (p: number) => void
  lang: Lang
}) {
  const maxPage = Math.max(1, Math.ceil(total / Math.max(1, pageSize)))
  return (
    <div className="admin-pager">
      <button
        className="admin-btn sm ghost"
        type="button"
        disabled={page <= 1}
        onClick={() => onPage(page - 1)}
      >
        {tt(lang, '上一页', 'Prev')}
      </button>
      <span>
        {tt(lang, '第', 'Page')} {page} / {maxPage}
        {tt(lang, ' 页', '')} · {tt(lang, '共', 'Total')} {total} {tt(lang, '条', 'items')}
      </span>
      <button
        className="admin-btn sm ghost"
        type="button"
        disabled={page >= maxPage}
        onClick={() => onPage(page + 1)}
      >
        {tt(lang, '下一页', 'Next')}
      </button>
    </div>
  )
}

// ---------------- 弹窗 ----------------
export function Modal({
  title,
  onClose,
  children,
  footer,
  size,
}: {
  title: string
  onClose: () => void
  children: ReactNode
  footer?: ReactNode
  size?: 'small' | 'wide'
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div className="admin-modal-mask">
      <div className={`admin-modal${size ? ` ${size}` : ''}`} role="dialog" aria-modal="true">
        <div className="admin-modal-head">
          <h3>{title}</h3>
          <button className="admin-btn sm ghost" type="button" onClick={onClose}>
            ×
          </button>
        </div>
        <div className="admin-modal-body">{children}</div>
        {footer && <div className="admin-modal-foot">{footer}</div>}
      </div>
    </div>
  )
}

/** 写操作二次确认弹窗 */
export function Confirm({
  lang,
  text,
  busy,
  onOk,
  onCancel,
}: {
  lang: Lang
  text: string
  busy?: boolean
  onOk: () => void
  onCancel: () => void
}) {
  return (
    <Modal
      title={tt(lang, '操作确认', 'Confirm')}
      onClose={onCancel}
      size="small"
      footer={
        <>
          <button className="admin-btn ghost" type="button" onClick={onCancel} disabled={busy}>
            {tt(lang, '取消', 'Cancel')}
          </button>
          <button className="admin-btn danger" type="button" onClick={onOk} disabled={busy}>
            {busy ? tt(lang, '处理中…', 'Working…') : tt(lang, '确认', 'Confirm')}
          </button>
        </>
      }
    >
      <p style={{ fontSize: 13, lineHeight: 1.8, color: '#d6e2f0' }}>{text}</p>
    </Modal>
  )
}

/** 折叠分组（长表单用） */
export function Collapse({
  title,
  children,
  defaultOpen = false,
}: {
  title: string
  children: ReactNode
  defaultOpen?: boolean
}) {
  const [open, setOpen] = useState(defaultOpen)
  return (
    <div className="admin-collapse">
      <button className="admin-collapse-head" type="button" onClick={() => setOpen(!open)}>
        <span>{title}</span>
        <span>{open ? '▲' : '▼'}</span>
      </button>
      {open && <div className="admin-collapse-body">{children}</div>}
    </div>
  )
}

/** 表单行：标签 + 控件 */
export function FormRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="form-row">
      <label>{label}</label>
      <div className="ctrl">{children}</div>
    </div>
  )
}

// ---------------- 分页列表 hook ----------------
export interface ListController<T> {
  list: T[]
  total: number
  page: number
  pageSize: number
  loading: boolean
  error: unknown
  setError: (e: unknown) => void
  /** 重新拉取：不传参刷新当前页，传参跳页 */
  reload: (target?: number) => void
  goto: (page: number) => void
}

/**
 * 分页列表统一加载：key 变化（筛选条件变了）时自动回到第 1 页重新拉取。
 * loader 用 ref 保存，避免调用方每次渲染新建函数导致重复请求。
 */
export function useList<T>(
  key: string,
  loader: (page: number, pageSize: number) => Promise<PageResult<T>>,
  pageSize = 20,
): ListController<T> {
  const loaderRef = useRef(loader)
  loaderRef.current = loader
  const [data, setData] = useState<PageResult<T>>({ list: [], total: 0 })
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const [tick, setTick] = useState(0)

  useEffect(() => {
    let alive = true
    setLoading(true)
    setError(null)
    loaderRef
      .current(page, pageSize)
      .then((res) => {
        if (!alive) return
        setData({ list: res.list || [], total: res.total || 0 })
      })
      .catch((e) => {
        if (!alive) return
        setData({ list: [], total: 0 })
        setError(e)
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => {
      alive = false
    }
  }, [key, page, pageSize, tick])

  const prevKey = useRef(key)
  useEffect(() => {
    if (prevKey.current !== key) {
      prevKey.current = key
      setPage(1)
    }
  }, [key])

  const reload = useCallback(
    (target?: number) => {
      if (target !== undefined && target !== page) setPage(target)
      else setTick((t) => t + 1)
    },
    [page],
  )

  return {
    list: data.list,
    total: data.total,
    page,
    pageSize,
    loading,
    error,
    setError,
    reload,
    goto: setPage,
  }
}
