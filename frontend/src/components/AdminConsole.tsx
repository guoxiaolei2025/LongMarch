// A02~A09 管理员后台控制台外壳：左侧导航 + 右侧内容区，按 user.role 控制页签可见性
import { useState } from 'react'
import type { AuthUser } from '../types'
import AssetsTab from './admin/AssetsTab'
import DashboardTab from './admin/DashboardTab'
import KnowledgeTab from './admin/KnowledgeTab'
import NodesTab from './admin/NodesTab'
import PersonsTab from './admin/PersonsTab'
import QuestionsTab from './admin/QuestionsTab'
import SettingsTab from './admin/SettingsTab'
import StatsTab from './admin/StatsTab'
import { tt, type Lang, type TabKey } from './admin/common'
import { roleLabel } from '../labels'
import '../admin.css'

interface NavDef {
  key: TabKey
  zh: string
  en: string
  icon: string
  /** 可见角色：1 管理员 2 讲师 */
  roles: number[]
}

const NAV: NavDef[] = [
  { key: 'dashboard', zh: '仪表盘', en: 'Dashboard', icon: '📊', roles: [1, 2] },
  { key: 'nodes', zh: '战斗节点管理', en: 'Battle nodes', icon: '🗺️', roles: [1] },
  { key: 'persons', zh: '长征人物管理', en: 'Persons', icon: '🧭', roles: [1] },
  { key: 'questions', zh: '题库管理', en: 'Question bank', icon: '❓', roles: [1] },
  { key: 'assets', zh: '素材资源库', en: 'Asset library', icon: '🖼️', roles: [1] },
  { key: 'knowledge', zh: '知识库管理', en: 'Knowledge base', icon: '📚', roles: [1] },
  { key: 'stats', zh: '学习数据统计', en: 'Statistics', icon: '📈', roles: [1, 2] },
  { key: 'settings', zh: '系统设置', en: 'Settings', icon: '⚙️', roles: [1] },
]

export default function AdminConsole(props: {
  lang: 'zh-CN' | 'en-US'
  user: AuthUser
  onClose: () => void
}) {
  const { lang, user, onClose } = props
  const tabs = NAV.filter((n) => n.roles.includes(user.role))
  const [tab, setTab] = useState<TabKey>(tabs.length > 0 ? tabs[0].key : 'dashboard')
  const current: Lang = lang

  const renderTab = () => {
    switch (tab) {
      case 'dashboard':
        return (
          <DashboardTab
            lang={current}
            allowed={tabs.map((t) => t.key)}
            onGoto={(next) => {
              // 仅允许跳转到当前角色可见的页签
              if (tabs.some((t) => t.key === next)) setTab(next)
            }}
          />
        )
      case 'nodes':
        return <NodesTab lang={current} />
      case 'persons':
        return <PersonsTab lang={current} />
      case 'questions':
        return <QuestionsTab lang={current} />
      case 'assets':
        return <AssetsTab lang={current} />
      case 'knowledge':
        return <KnowledgeTab lang={current} />
      case 'stats':
        return <StatsTab lang={current} />
      case 'settings':
        return <SettingsTab lang={current} user={user} />
      default:
        return null
    }
  }

  return (
    <div className="admin-console">
      <div className="admin-top">
        <div className="admin-top-title">
          <h2>🚩 {tt(lang, '红军长征足迹数字展 · 管理后台', 'Long March Digital Exhibition · Console')}</h2>
          <small>
            {user.nickname || user.username}（{roleLabel(user.role, lang)}）
          </small>
        </div>
        <div className="admin-top-user">
          <button className="admin-btn ghost" type="button" onClick={onClose}>
            {tt(lang, '返回展馆', 'Back to exhibition')}
          </button>
        </div>
      </div>

      <div className="admin-body">
        <nav className="admin-nav" aria-label={tt(lang, '后台导航', 'Console navigation')}>
          {tabs.map((n) => (
            <button
              key={n.key}
              className={`admin-nav-item${tab === n.key ? ' active' : ''}`}
              type="button"
              aria-current={tab === n.key ? 'page' : undefined}
              onClick={() => setTab(n.key)}
            >
              <span className="ico" aria-hidden="true">
                {n.icon}
              </span>
              <span>{tt(lang, n.zh, n.en)}</span>
            </button>
          ))}
        </nav>

        <main className="admin-content">
          {tabs.length === 0 ? (
            <div className="admin-empty">
              <span>🔒</span>
              <span>
                {tt(
                  lang,
                  '当前账号没有后台访问权限，请联系系统管理员。',
                  'This account has no console access. Please contact the administrator.',
                )}
              </span>
              <button className="admin-btn ghost" type="button" onClick={onClose}>
                {tt(lang, '关闭', 'Close')}
              </button>
            </div>
          ) : (
            renderTab()
          )}
        </main>
      </div>
    </div>
  )
}
