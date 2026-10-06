// A02 后台首页（仪表盘）：数据概览卡片，点击卡片跳转到对应页签
import { useCallback, useEffect, useState } from 'react'
import { adminApi } from '../../api'
import type { AdminOverview } from '../../types'
import {
  Empty,
  Loading,
  TipBar,
  errText,
  tt,
  type Lang,
  type TabKey,
} from './common'

interface CardDef {
  field: keyof AdminOverview
  zh: string
  en: string
  tab: TabKey
  /** true 表示「待处理」类指标，数字不为 0 时用警示色 */
  alert?: boolean
}

const CARDS: CardDef[] = [
  { field: 'nodes', zh: '战斗节点', en: 'Nodes', tab: 'nodes' },
  { field: 'battles', zh: '战斗史料', en: 'Battles', tab: 'nodes' },
  { field: 'persons', zh: '长征人物', en: 'Persons', tab: 'persons' },
  { field: 'questions', zh: '题目总数', en: 'Questions', tab: 'questions' },
  { field: 'pending_questions', zh: '待审题目', en: 'Pending questions', tab: 'questions', alert: true },
  { field: 'assets', zh: '素材总数', en: 'Assets', tab: 'assets' },
  { field: 'pending_assets', zh: '待审素材', en: 'Pending assets', tab: 'assets', alert: true },
  { field: 'reviews', zh: '知识库变更', en: 'KB changes', tab: 'knowledge' },
  { field: 'pending_reviews', zh: '待审知识库变更', en: 'Pending KB changes', tab: 'knowledge', alert: true },
  { field: 'crawl_tasks', zh: '采集任务', en: 'Crawl tasks', tab: 'knowledge' },
  { field: 'exam_attempts', zh: '答题人次', en: 'Exam attempts', tab: 'stats' },
  { field: 'certificates', zh: '研学证书', en: 'Certificates', tab: 'stats' },
  { field: 'users', zh: '系统用户', en: 'Users', tab: 'settings' },
]

export default function DashboardTab({
  lang,
  onGoto,
  allowed,
}: {
  lang: Lang
  onGoto: (tab: TabKey) => void
  /** 当前角色可见的页签；未包含的卡片置灰不可跳转（讲师账号受限） */
  allowed?: TabKey[]
}) {
  const [data, setData] = useState<AdminOverview | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const canOpen = (tab: TabKey) => !allowed || allowed.includes(tab)

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      setData(await adminApi.dashboard())
    } catch (e) {
      setData(null)
      setError(errText(e, lang))
    } finally {
      setLoading(false)
    }
  }, [lang])

  useEffect(() => {
    void load()
  }, [load])

  return (
    <div>
      <h3 className="admin-page-title">{tt(lang, '仪表盘', 'Dashboard')}</h3>
      <p className="admin-page-desc">
        {tt(
          lang,
          '内容与运营数据概览，点击卡片可直接跳转到对应管理页签。',
          'Overview of content and operations. Click a card to jump to the related tab.',
        )}
      </p>

      {error && <TipBar kind="error" text={error} onClose={() => setError('')} />}

      <div className="admin-toolbar">
        <button className="admin-btn ghost" type="button" onClick={() => void load()} disabled={loading}>
          {tt(lang, '刷新', 'Refresh')}
        </button>
      </div>

      {loading && !data ? (
        <Loading lang={lang} />
      ) : !data ? (
        <Empty lang={lang} />
      ) : (
        <>
          <div className="admin-cards">
            {CARDS.map((c) => {
              const value = Number(data[c.field] ?? 0)
              const open = canOpen(c.tab)
              return (
                <button
                  key={c.field}
                  className={`admin-card${c.alert && value > 0 ? ' warn' : ''}`}
                  type="button"
                  disabled={!open}
                  title={
                    open
                      ? undefined
                      : tt(
                          lang,
                          '当前角色无该模块权限，请联系管理员',
                          'Your role cannot access this module. Please contact the administrator.',
                        )
                  }
                  onClick={() => open && onGoto(c.tab)}
                >
                  <span className="label">{tt(lang, c.zh, c.en)}</span>
                  <span className="num">{value}</span>
                </button>
              )
            })}
          </div>

          <div className="admin-card-block" style={{ marginTop: 16 }}>
            <h3>{tt(lang, '其他指标', 'More metrics')}</h3>
            <div className="admin-kv">
              <div>
                <span>{tt(lang, '内容审核提醒', 'Review backlog')}</span>
                {tt(lang, '题目', 'Questions')} {data.pending_questions} · {tt(lang, '素材', 'Assets')}{' '}
                {data.pending_assets} · {tt(lang, '知识库', 'KB')} {data.pending_reviews}
              </div>
              <div>
                <span>{tt(lang, '运营规模', 'Scale')}</span>
                {tt(lang, '节点', 'Nodes')} {data.nodes} · {tt(lang, '人物', 'Persons')} {data.persons} ·{' '}
                {tt(lang, '题目', 'Questions')} {data.questions}
              </div>
              <div>
                <span>{tt(lang, '研学成果', 'Learning results')}</span>
                {tt(lang, '答题', 'Attempts')} {data.exam_attempts} · {tt(lang, '证书', 'Certificates')}{' '}
                {data.certificates} · {tt(lang, '用户', 'Users')} {data.users}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  )
}
