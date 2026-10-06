// 答题研学模块公共类型与工具函数（中英双语、乱序、三态提示等）

import { useCallback, useEffect, useState } from 'react'
import type { JSX } from 'react'

export type Lang = 'zh-CN' | 'en-US'

export type Translate = (zh: string, en: string) => string

/** 生成双语取词函数：lang 为中文时取中文，否则取英文 */
export function makeT(lang: Lang): Translate {
  return (zh, en) => (lang === 'zh-CN' ? zh : en)
}

const TYPE_LABELS: Record<number, { zh: string; en: string }> = {
  1: { zh: '单选题', en: 'Single choice' },
  2: { zh: '多选题', en: 'Multiple choice' },
  3: { zh: '判断题', en: 'True / False' },
}

/** 题型标签：1单选 2多选 3判断 */
export function typeLabel(questionType: number, lang: Lang): string {
  const item = TYPE_LABELS[questionType]
  if (!item) return lang === 'zh-CN' ? '题目' : 'Question'
  return lang === 'zh-CN' ? item.zh : item.en
}

/** Fisher–Yates 乱序（返回新数组，不修改入参） */
export function shuffle<T>(input: ReadonlyArray<T>): T[] {
  const arr = input.slice()
  for (let i = arr.length - 1; i > 0; i -= 1) {
    const j = Math.floor(Math.random() * (i + 1))
    const tmp = arr[i]
    arr[i] = arr[j]
    arr[j] = tmp
  }
  return arr
}

/** 统一错误文案 */
export function errText(error: unknown, lang: Lang): string {
  const msg = error instanceof Error ? error.message : String(error)
  return lang === 'zh-CN' ? `操作失败：${msg}` : `Failed: ${msg}`
}

/** 百分比展示（后端 accuracy 按百分数返回） */
export function pct(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  return `${Math.round(value * 10) / 10}%`
}

/** 日期时间展示（yyyy-MM-dd HH:mm） */
export function fmtTime(value: string | null | undefined, lang: Lang): string {
  if (!value) return lang === 'zh-CN' ? '—' : '—'
  const d = new Date(value.replace(' ', 'T'))
  if (Number.isNaN(d.getTime())) return value
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

/** 仅日期展示（yyyy-MM-dd） */
export function fmtDate(value: string | null | undefined): string {
  if (!value) return '—'
  return value.slice(0, 10)
}

/** 三态提示块：loading / error / empty */
export function StateBlock(props: {
  kind: 'loading' | 'error' | 'empty'
  lang: Lang
  text?: string
  onRetry?: () => void
}): JSX.Element {
  const t = makeT(props.lang)
  const fallback =
    props.kind === 'loading'
      ? t('加载中…', 'Loading…')
      : props.kind === 'error'
        ? t('加载失败，请稍后重试', 'Failed to load, please try again')
        : t('暂无数据', 'No data yet')
  return (
    <div className={`exam-state${props.kind === 'error' ? ' error' : ''}`}>
      <p>{props.text || fallback}</p>
      {props.onRetry ? (
        <button type="button" className="exam-btn ghost sm" onClick={props.onRetry}>
          {t('重试', 'Retry')}
        </button>
      ) : null}
    </div>
  )
}

/** 加载态封装：统一处理 loading / error / reload */
export function useAsyncData<T>(
  loader: () => Promise<T>,
  deps: ReadonlyArray<unknown>,
): { data: T | null; loading: boolean; error: string | null; reload: () => void } {
  const [data, setData] = useState<T | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [tick, setTick] = useState(0)
  const reload = useCallback(() => setTick((v) => v + 1), [])

  useEffect(() => {
    let alive = true
    setLoading(true)
    setError(null)
    loader()
      .then((res) => {
        if (alive) setData(res)
      })
      .catch((e: unknown) => {
        if (alive) setError(e instanceof Error ? e.message : String(e))
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => {
      alive = false
    }
    // loader 每次渲染都会重建，依赖由调用方通过 deps 显式声明
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick])

  return { data, loading, error, reload }
}
