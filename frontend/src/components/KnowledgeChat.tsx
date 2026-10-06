import { useEffect, useRef, useState } from 'react'
import { askKnowledge } from '../api'
import './knowledge.css'

interface Message {
  role: 'user' | 'assistant'
  text: string
  citations?: string[]
  /** raw/ 原始素材引用（未经审核）——用于在引用区单独标注出处层级 */
  rawCitations?: string[]
}

/**
 * 知识库问答浮层（U10）。
 *
 * 入口在顶栏导航（`App.tsx`）而非地图上的悬浮球：原先固定在右下角的悬浮球会压住
 * 地图右下角的「终点」标签、战斗详情面板与设置面板，造成页面干扰；
 * 《原型页面清单》U01 也要求知识库问答作为顶部导航/移动端汉堡菜单的入口。
 */
export default function KnowledgeChat({
  lang,
  open,
  onClose,
}: {
  lang: 'zh-CN' | 'en-US'
  open: boolean
  onClose: () => void
}) {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const bodyRef = useRef<HTMLDivElement | null>(null)
  const inputRef = useRef<HTMLInputElement | null>(null)

  const t = (zh: string, en: string) => (lang === 'zh-CN' ? zh : en)

  // 新消息自动滚到底部（移动端软键盘弹出时同样适用）
  useEffect(() => {
    const el = bodyRef.current
    if (el) el.scrollTop = el.scrollHeight
  }, [messages, loading, open])

  // 打开时：PC 端聚焦输入框（移动端不聚焦，避免立刻弹出软键盘）；Esc 关闭
  useEffect(() => {
    if (!open) return
    if (window.matchMedia('(min-width: 769px)').matches) inputRef.current?.focus()
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  const send = async () => {
    if (!input.trim() || loading) return
    const q = input.trim()
    setInput('')
    setMessages((m) => [...m, { role: 'user', text: q }])
    setLoading(true)
    try {
      const data = await askKnowledge(q, lang)
      setMessages((m) => [
        ...m,
        {
          role: 'assistant',
          text: data.answer || t('暂无回答', 'No answer'),
          citations: data.citations || [],
          rawCitations: data.raw_citations || [],
        },
      ])
    } catch (e) {
      setMessages((m) => [
        ...m,
        {
          role: 'assistant',
          text: t('网络错误，请稍后再试', 'Network error, please retry'),
        },
      ])
    }
    setLoading(false)
  }

  if (!open) return null

  return (
    <div className="chat-panel" role="dialog" aria-label={t('长征知识问答', 'Long March Q&A')}>
      <div className="chat-head">
        <h2>💬 {t('长征知识问答', 'Long March Q&A')}</h2>
        <button className="close-btn" onClick={onClose}>
          {t('关闭', 'Close')}
        </button>
      </div>

      <div className="chat-body" ref={bodyRef}>
        {messages.length === 0 && (
          <div className="chat-empty">
            {t('提问关于长征的任何问题', 'Ask anything about the Long March')}
            <small>
              {t(
                '回答基于党史官网等权威史料知识库，并标注引用页面',
                'Answers come from the curated wiki and cite source pages',
              )}
            </small>
          </div>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`chat-msg ${m.role}`}>
            <div className="chat-bubble">{m.text}</div>
            {m.citations && m.citations.length > 0 && (
              <div className="chat-citations">
                {t('引用', 'Citations')}：
                {m.citations.map((c) => (
                  <code key={c} className={c.startsWith('raw/') ? 'is-raw' : undefined}>
                    {c}
                    {c.startsWith('raw/') && (
                      <em className="chat-raw-tag">{t('原始素材·未经审核', 'raw · unreviewed')}</em>
                    )}
                  </code>
                ))}
              </div>
            )}
          </div>
        ))}
        {loading && <div className="chat-loading">{t('检索知识库中…', 'Searching the wiki…')}</div>}
      </div>

      <div className="chat-input">
        <input
          ref={inputRef}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && send()}
          placeholder={t('输入问题...', 'Type question...')}
          enterKeyHint="send"
        />
        <button className="tap-target" onClick={send} disabled={loading || !input.trim()}>
          {t('发送', 'Send')}
        </button>
      </div>
    </div>
  )
}
