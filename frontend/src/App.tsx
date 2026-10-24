import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
// 地图场景（three + drei）体积最大，按需懒加载：首屏先出壳，再异步拉取 3D 场景
const MapScene = lazy(() => import('./components/MapScene'))
import DetailPanel from './components/DetailPanel'
import PersonSidebar from './components/PersonSidebar'
import SettingPanel from './components/SettingPanel'
import ExamPanel from './components/ExamPanel'
import KnowledgeChat from './components/KnowledgeChat'
import AuthPanel from './components/AuthPanel'
import ChangePasswordPanel from './components/ChangePasswordPanel'
import AdminConsole from './components/AdminConsole'
import {
  fetchMe,
  fetchNodes,
  fetchSiteConfig,
  getStoredUser,
  logout,
  onUnauthorized,
  setStoredUser,
  setToken,
} from './api'
import type { AuthUser, MapNode, SiteConfig } from './types'
import { roleLabel } from './labels'
import {
  DEFAULT_AUDIO_PREFS,
  loadAudioPrefs,
  saveAudioPrefs,
  type VoiceGender,
  type VoiceScene,
} from './prefs'
import './App.css'

/** 响应式断点：≤768px 视为手机端（PRD 移动端适配） */
function useIsMobile() {
  const [isMobile, setIsMobile] = useState(
    typeof window !== 'undefined' ? window.matchMedia('(max-width: 768px)').matches : false,
  )
  useEffect(() => {
    const mq = window.matchMedia('(max-width: 768px)')
    const handler = (e: MediaQueryListEvent) => setIsMobile(e.matches)
    mq.addEventListener('change', handler)
    return () => mq.removeEventListener('change', handler)
  }, [])
  return isMobile
}

export default function App() {
  const [lang, setLang] = useState<'zh-CN' | 'en-US'>('zh-CN')
  const [nodes, setNodes] = useState<MapNode[]>([])
  const [selected, setSelected] = useState<MapNode | null>(null)
  /** 非路线战例（无地图点位）：人物页跳转时按 battle_id 打开详情 */
  const [detachedBattle, setDetachedBattle] = useState<{ id: number; name: string } | null>(null)
  const [showPersons, setShowPersons] = useState(false)
  const [personFocus, setPersonFocus] = useState<number | undefined>(undefined)
  const [showSettings, setShowSettings] = useState(false)
  const [showKnowledge, setShowKnowledge] = useState(false)
  const [showExam, setShowExam] = useState(false)
  const [showAuth, setShowAuth] = useState(false)
  const [showChangePassword, setShowChangePassword] = useState(false)
  const [showAdmin, setShowAdmin] = useState(false)
  const [collapsed, setCollapsed] = useState(false)
  const [error, setError] = useState('')
  const [flyTarget, setFlyTarget] = useState<[number, number, number] | null>(null)
  // 背景音乐：**默认开启**（系统启动/进入即尝试播放），用户可在「声音设置」中关闭。
  // 开关不持久化：每次进入都回到"开启"，符合展馆"开馆即有背景音乐"的要求；
  // 浏览器自动播放策略由下面的 effect 用"首次手势补播"兜底。
  const [bgmOn, setBgmOn] = useState(true)
  // 页脚（史料来源）可向下收起：收起后仅保留底部「▲ 史料来源」把手，点击展开
  const [footerCollapsed, setFooterCollapsed] = useState(false)
  // 音频偏好（背景音乐音量 / 讲解音量 / 三种场景音色）从 localStorage 恢复，调整后自动保存
  const [initialPrefs] = useState(loadAudioPrefs)
  const [battleVoice, setBattleVoice] = useState<VoiceGender>(initialPrefs.battleVoice)
  const [poemVoice, setPoemVoice] = useState<VoiceGender>(initialPrefs.poemVoice)
  const [personVoice, setPersonVoice] = useState<VoiceGender>(initialPrefs.personVoice)
  const [bgmVolume, setBgmVolume] = useState(initialPrefs.bgmVolume)
  const [narrateVolume, setNarrateVolume] = useState(initialPrefs.narrateVolume)
  const [user, setUser] = useState<AuthUser | null>(() => getStoredUser())
  const [menuOpen, setMenuOpen] = useState(false)
  const [userMenuOpen, setUserMenuOpen] = useState(false)
  const [site, setSite] = useState<SiteConfig | null>(null)
  const bgmRef = useRef<HTMLAudioElement | null>(null)
  const isMobile = useIsMobile()

  // 站点公开配置（A09 后台可维护站点名/页脚/证书标题）
  useEffect(() => {
    fetchSiteConfig().then(setSite).catch(() => setSite(null))
  }, [])

  // 恢复登录态：令牌失效时统一清理
  useEffect(() => {
    onUnauthorized(() => {
      setUser(null)
      setShowAdmin(false)
    })
    return () => onUnauthorized(null)
  }, [])

  useEffect(() => {
    if (!localStorage.getItem('lm_token')) return
    fetchMe()
      .then((u) => {
        setUser(u)
        setStoredUser(u)
      })
      .catch(() => {
        setUser(null)
        setStoredUser(null)
      })
  }, [])

  useEffect(() => {
    if (bgmRef.current) bgmRef.current.volume = bgmVolume
  }, [bgmVolume])

  // 音频偏好持久化：仅在用户主动调整时写入 localStorage（挂载时不写）
  // 这样"默认值"不会被固化进存储——后续若调整默认值，从未改过设置的用户能直接受益。
  // 背景音乐开关不持久化：每次进入默认开启（展馆要求），关闭仅在本次会话内生效。
  const updateBgmVolume = (v: number) => {
    setBgmVolume(v)
    saveAudioPrefs({ bgmVolume: v })
  }
  const updateNarrateVolume = (v: number) => {
    setNarrateVolume(v)
    saveAudioPrefs({ narrateVolume: v })
  }
  // 三种场景各自设置音色（战斗讲解 / 诗词朗诵 / 人物朗读）
  const updateVoice = (scene: VoiceScene, gender: VoiceGender) => {
    if (scene === 'battle') {
      setBattleVoice(gender)
      saveAudioPrefs({ battleVoice: gender })
    } else if (scene === 'poem') {
      setPoemVoice(gender)
      saveAudioPrefs({ poemVoice: gender })
    } else {
      setPersonVoice(gender)
      saveAudioPrefs({ personVoice: gender })
    }
  }
  const resetAudioPrefs = () => {
    setBgmOn(true) // 恢复默认：背景音乐重新开启
    setBgmVolume(DEFAULT_AUDIO_PREFS.bgmVolume)
    setNarrateVolume(DEFAULT_AUDIO_PREFS.narrateVolume)
    setBattleVoice(DEFAULT_AUDIO_PREFS.battleVoice)
    setPoemVoice(DEFAULT_AUDIO_PREFS.poemVoice)
    setPersonVoice(DEFAULT_AUDIO_PREFS.personVoice)
    saveAudioPrefs({ ...DEFAULT_AUDIO_PREFS })
  }

  // 页脚（史料来源）默认常驻显示，可点「▼ 收起」向下收起为把手（按产品要求恢复可收起）

  useEffect(() => {
    if (!bgmOn) {
      bgmRef.current?.pause()
      return
    }
    // 懒加载：首次需要播放时创建并加载 bgm.mp3（约 10.6MB），避免与首屏资源抢带宽
    if (!bgmRef.current) {
      // 用 DOM 元素（而非 new Audio）挂到 body 下：便于无障碍/调试/自动化检查，且不渲染控件
      const el = document.createElement('audio')
      el.src = '/bgm.mp3'
      el.loop = true
      el.preload = 'auto'
      el.hidden = true
      el.dataset.role = 'bgm'
      document.body.appendChild(el)
      bgmRef.current = el
    }
    const el = bgmRef.current
    el.volume = bgmVolume

    // 默认开启背景音乐：进入页面即尝试播放。
    // 浏览器自动播放策略通常会拦截"无手势的带声音播放"——此时**不把开关关掉**，
    // 而是登记一次性手势监听，用户第一次点击/按键/触摸时自动开始播放（仍保持"默认开启"）。
    let cancelled = false
    let cleanupGesture: (() => void) | null = null

    const armGestureStart = () => {
      const onGesture = () => {
        cleanupGesture?.()
        cleanupGesture = null
        if (!cancelled) void el.play().catch(() => {})
      }
      window.addEventListener('pointerdown', onGesture, true)
      window.addEventListener('keydown', onGesture, true)
      window.addEventListener('touchstart', onGesture, { capture: true, passive: true })
      cleanupGesture = () => {
        window.removeEventListener('pointerdown', onGesture, true)
        window.removeEventListener('keydown', onGesture, true)
        window.removeEventListener('touchstart', onGesture, true)
      }
    }

    void el.play().catch(() => {
      // 被自动播放策略拦截：等首次用户交互再启动
      if (!cancelled) armGestureStart()
    })

    return () => {
      cancelled = true
      cleanupGesture?.()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bgmOn])

  // 全局弹层无障碍：Esc 关闭最上层弹窗；Tab/Shift+Tab 焦点陷阱限制在当前弹窗内
  // （覆盖战斗详情、人物专题、声音设置、知识问答、答题、管理后台六类面板，无需逐组件改造）
  useEffect(() => {
    const PANELS = '.detail-panel, .person-sidebar, .setting-panel, .chat-panel, .exam-shell, .admin-console'
    const FOCUSABLE =
      'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
    const visiblePanels = () =>
      Array.from(document.querySelectorAll<HTMLElement>(PANELS)).filter((el) => el.offsetParent !== null)
    const onKey = (e: KeyboardEvent) => {
      const panels = visiblePanels()
      if (!panels.length) return
      const top = panels[panels.length - 1]
      if (e.key === 'Escape') {
        const btn = top.querySelector<HTMLElement>('.lm-close, .close-btn')
        if (btn) {
          e.preventDefault()
          e.stopPropagation()
          btn.click()
        }
        return
      }
      if (e.key !== 'Tab') return
      const items = Array.from(top.querySelectorAll<HTMLElement>(FOCUSABLE)).filter((el) => el.offsetParent !== null)
      if (!items.length) return
      const first = items[0]
      const last = items[items.length - 1]
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault()
        last.focus()
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault()
        first.focus()
      }
    }
    document.addEventListener('keydown', onKey, true)
    return () => document.removeEventListener('keydown', onKey, true)
  }, [])

  useEffect(() => {
    fetchNodes(lang)
      .then(setNodes)
      .catch((e) => setError(String(e)))
  }, [lang])

  useEffect(() => {
    document.documentElement.lang = lang
    const name = site ? (lang === 'zh-CN' ? site.name_zh : site.name_en) : ''
    document.title =
      name || (lang === 'zh-CN' ? '红军长征足迹数字展' : 'Long March Digital Exhibition')
  }, [lang, site])

  const title = site
    ? lang === 'zh-CN'
      ? site.name_zh
      : site.name_en
    : lang === 'zh-CN'
      ? '红军长征足迹数字展'
      : 'Long March Digital Exhibition'
  const footer = site
    ? lang === 'zh-CN'
      ? site.footer_zh
      : site.footer_en
    : ''
  const t = useCallback((zh: string, en: string) => (lang === 'zh-CN' ? zh : en), [lang])

  const handleSelect = (n: MapNode) => {
    setSelected(n)
    const [x, y] = [Number(n.longitude) - 109, Number(n.latitude) - 31]
    setFlyTarget([x, y, 8])
  }

  /** 打开人物专题（可从战斗详情关联人物跳转，PRD 2.6.1） */
  const openPersons = (personId?: number) => {
    setPersonFocus(personId)
    setSelected(personId ? null : selected)
    setShowPersons(true)
    setMenuOpen(false)
  }

  const closeNav = () => setMenuOpen(false)

  const handleLogout = async () => {
    try {
      await logout()
    } catch {
      /* 令牌可能已失效，忽略 */
    }
    setToken(null)
    setStoredUser(null)
    setUser(null)
    setShowAdmin(false)
    setUserMenuOpen(false)
  }

  return (
    <div className="app">
      {!collapsed && (
        <header className="top-bar">
          <h1 className="app-title">{title}</h1>

          <button
            className="mobile-nav-toggle"
            aria-label={t('菜单', 'Menu')}
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen((v) => !v)}
          >
            {menuOpen ? '✕' : '☰'}
          </button>

          {/*
            顶栏分两区，用一条竖线分隔，避免按钮一锅端造成的"找不到重点"：
            ① 内容导航（PRD《原型页面清单》U01 顺序：长征人物 → 答题研学 → 知识库问答）
            ② 工具区（语言切换 → 声音设置 → 账号 → 收起顶栏），按"使用频率 + 是否需要登录"排序
          */}
          <nav className={`top-actions ${menuOpen ? 'mobile-open' : ''}`}>
            <button
              className="person-btn nav-main tap-target"
              title={t('长征人物专题', 'Key figures of the Long March')}
              onClick={() => openPersons()}
            >
              👥 {t('人物专题', 'Key Figures')}
            </button>
            <button
              className="person-btn nav-main tap-target"
              title={t('答题研学（练习 / 闯关 / 错题本）', 'Quiz: practice, levels, wrong answers')}
              onClick={() => {
                setShowExam(true)
                closeNav()
              }}
            >
              📝 {t('答题研学', 'Quiz')}
            </button>
            <button
              className="person-btn nav-main tap-target"
              title={t('基于知识库的长征史实问答', 'Q&A over the curated Long March wiki')}
              onClick={() => {
                setShowKnowledge(true)
                closeNav()
              }}
            >
              💬 {t('知识问答', 'Q&A')}
            </button>

            <span className="nav-divider" aria-hidden="true" />

            <button
              className="lang-btn nav-util tap-target"
              title={t('切换中文 / English', 'Switch 中文 / English')}
              onClick={() => {
                setLang(lang === 'zh-CN' ? 'en-US' : 'zh-CN')
                closeNav()
              }}
            >
              {lang === 'zh-CN' ? 'EN' : '中文'}
            </button>
            <button
              className="person-btn nav-util tap-target"
              title={t('背景音乐、讲解音量与音色', 'Music, narration volume and voice')}
              onClick={() => {
                setShowSettings(true)
                closeNav()
              }}
            >
              🔊 {t('声音设置', 'Sound')}
            </button>

            {user ? (
              <div className="user-menu">
                <button
                  className="user-chip nav-util tap-target"
                  onClick={() => setUserMenuOpen((v) => !v)}
                  aria-expanded={userMenuOpen}
                  title={t('账号菜单：管理后台 / 修改密码 / 退出', 'Account: console, password, sign out')}
                >
                  {user.nickname || user.username}
                  <small>{roleLabel(user.role, lang)}</small>
                </button>
                {userMenuOpen && (
                  <div className="user-menu-list">
                    {user.role === 1 && (
                      <button
                        className="user-menu-item tap-target"
                        onClick={() => {
                          setShowAdmin(true)
                          setUserMenuOpen(false)
                          closeNav()
                        }}
                      >
                        🛠 {t('管理后台', 'Admin Console')}
                      </button>
                    )}
                    {user.role === 2 && (
                      <button
                        className="user-menu-item tap-target"
                        onClick={() => {
                          setShowAdmin(true)
                          setUserMenuOpen(false)
                          closeNav()
                        }}
                      >
                        📊 {t('讲师看板', 'Lecturer Board')}
                      </button>
                    )}
                    <button
                      className="user-menu-item tap-target"
                      onClick={() => {
                        setShowChangePassword(true)
                        setUserMenuOpen(false)
                        closeNav()
                      }}
                    >
                      🔑 {t('修改密码', 'Change password')}
                    </button>
                    <button className="user-menu-item tap-target" onClick={handleLogout}>
                      ⎋ {t('退出登录', 'Sign out')}
                    </button>
                  </div>
                )}
              </div>
            ) : (
              <button
                className="lang-btn nav-util tap-target"
                title={t('登录或注册研学学习者账号', 'Sign in or create an account')}
                onClick={() => {
                  setShowAuth(true)
                  closeNav()
                }}
              >
                👤 {t('登录/注册', 'Sign in')}
              </button>
            )}

            <button
              className="lang-btn nav-util tap-target"
              title={t('收起顶栏，地图全屏', 'Hide the header for a full-screen map')}
              aria-label={t('收起顶栏', 'Hide header')}
              onClick={() => setCollapsed(true)}
            >
              ▲
            </button>
          </nav>
        </header>
      )}

      {collapsed && (
        <button className="expand-fab tap-target" onClick={() => setCollapsed(false)}>
          ☰
        </button>
      )}

      <main className="map-wrap">
        {error ? (
          <div className="error-tip">
            {t('后端未连接：请先启动 FastAPI（localhost:8000）。', 'Backend offline: start FastAPI on localhost:8000')}
            {error}
          </div>
        ) : (
          <>
            <Suspense fallback={<div className="map-loading">{t('地图加载中…', 'Loading map…')}</div>}>
              <MapScene
                nodes={nodes}
                selectedId={selected?.id ?? null}
                onSelect={handleSelect}
                flyTarget={flyTarget}
                lang={lang}
              />
            </Suspense>
            {/* 起点/终点标签已并入地图标签层（MapScene 自绘，恒显示）；
                此前因 drei <Html> 的初始渲染竞态导致地图上偶发看不见，才退化为左下/右下角标，现已废弃 */}
          </>
        )}
      </main>

      {footer && !footerCollapsed && (
        <footer className="app-footer">
          <span className="footer-note">{footer}</span>
          <button
            type="button"
            className="footer-toggle tap-target"
            onClick={() => setFooterCollapsed(true)}
            aria-expanded
            title={t('收起页脚', 'Collapse footer')}
          >
            ▼ {t('收起', 'Collapse')}
          </button>
        </footer>
      )}

      {/* 真正收起：页脚组件整体移出，仅保留右下角悬浮把手（点击展开） */}
      {footer && footerCollapsed && (
        <button
          type="button"
          className="footer-expand tap-target"
          onClick={() => setFooterCollapsed(false)}
          aria-expanded={false}
          title={t('展开史料来源', 'Show sources')}
        >
          ▲ {t('史料来源', 'Sources')}
        </button>
      )}

      {selected && (
        <DetailPanel
          node={selected}
          lang={lang}
          onClose={() => setSelected(null)}
          battleVoice={battleVoice}
          poemVoice={poemVoice}
          narrateVolume={narrateVolume}
          onOpenPerson={(pid) => openPersons(pid)}
        />
      )}
      {/* 非路线战例（如忠堡、独树镇）：地图上没有对应点位，按 battle_id 打开详情 */}
      {detachedBattle && (
        <DetailPanel
          node={{
            id: 0,
            node_type: 2,
            node_sort: 9999,
            longitude: 0,
            latitude: 0,
            icon_key: null,
            name: detachedBattle.name,
            brief: null,
          }}
          battleId={detachedBattle.id}
          title={detachedBattle.name}
          lang={lang}
          onClose={() => setDetachedBattle(null)}
          battleVoice={battleVoice}
          poemVoice={poemVoice}
          narrateVolume={narrateVolume}
          onOpenPerson={(pid) => openPersons(pid)}
        />
      )}
      {showPersons && (
        <PersonSidebar
          lang={lang}
          personVoice={personVoice}
          onClose={() => {
            setShowPersons(false)
            setPersonFocus(undefined)
          }}
          initialPersonId={personFocus}
          onOpenBattle={(battle) => {
            setShowPersons(false)
            if (battle.node_id != null) {
              const target = nodes.find((n) => n.id === battle.node_id)
              if (target) handleSelect(target)
              return
            }
            // 非路线战例：地图上没有点位，直接按 battle_id 打开详情
            setSelected(null)
            setDetachedBattle({ id: battle.id, name: battle.name || `战斗 ${battle.id}` })
          }}
        />
      )}
      {showExam && (
        <ExamPanel
          lang={lang}
          onClose={() => setShowExam(false)}
          user={user}
          onOpenAuth={() => setShowAuth(true)}
        />
      )}
      {showSettings && (
        <SettingPanel
          lang={lang}
          bgmOn={bgmOn}
          onToggleBgm={() => setBgmOn(!bgmOn)}
          bgmVolume={bgmVolume}
          onBgmVolume={updateBgmVolume}
          narrateVolume={narrateVolume}
          onNarrateVolume={updateNarrateVolume}
          battleVoice={battleVoice}
          poemVoice={poemVoice}
          personVoice={personVoice}
          onVoiceChange={updateVoice}
          onResetPrefs={resetAudioPrefs}
          onClose={() => setShowSettings(false)}
        />
      )}
      <KnowledgeChat
        lang={lang}
        open={showKnowledge}
        onClose={() => setShowKnowledge(false)}
      />
      {showAuth && (
        <AuthPanel
          lang={lang}
          onClose={() => setShowAuth(false)}
          onSuccess={(u) => {
            setUser(u)
            setShowAuth(false)
          }}
        />
      )}
      {showChangePassword && user && (
        <ChangePasswordPanel lang={lang} username={user.username} onClose={() => setShowChangePassword(false)} />
      )}
      {showAdmin && user && (
        <AdminConsole lang={lang} user={user} onClose={() => setShowAdmin(false)} />
      )}
      {isMobile && menuOpen && <div className="mobile-scrim" onClick={closeNav} />}
    </div>
  )
}
