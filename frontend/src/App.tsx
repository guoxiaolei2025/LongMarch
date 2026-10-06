import { useCallback, useEffect, useRef, useState } from 'react'
import MapScene from './components/MapScene'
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
  const [bgmOn, setBgmOn] = useState(false)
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
  // 背景音乐开关不持久化：自动播放策略要求首次播放必须由用户手势触发。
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
    setBgmVolume(DEFAULT_AUDIO_PREFS.bgmVolume)
    setNarrateVolume(DEFAULT_AUDIO_PREFS.narrateVolume)
    setBattleVoice(DEFAULT_AUDIO_PREFS.battleVoice)
    setPoemVoice(DEFAULT_AUDIO_PREFS.poemVoice)
    setPersonVoice(DEFAULT_AUDIO_PREFS.personVoice)
    saveAudioPrefs({ ...DEFAULT_AUDIO_PREFS })
  }

  // 页脚（史料来源）常驻显示；此前尝试过的"可向下收起"因体验改善有限已回退

  useEffect(() => {
    if (!bgmOn) {
      bgmRef.current?.pause()
      return
    }
    // 懒加载：仅在用户首次开启背景音乐时创建并加载 bgm.mp3（约 10.6MB），
    // 避免首屏/移动端为未播放的音频付出流量与加载耗时（PRD 3.7 资源懒加载）
    if (!bgmRef.current) {
      bgmRef.current = new Audio('/bgm.mp3')
      bgmRef.current.loop = true
      bgmRef.current.preload = 'none'
    }
    bgmRef.current.volume = bgmVolume
    bgmRef.current.play().catch(() => setBgmOn(false))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bgmOn])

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
            <MapScene
              nodes={nodes}
              selectedId={selected?.id ?? null}
              onSelect={handleSelect}
              flyTarget={flyTarget}
              lang={lang}
            />
            {nodes
              .filter((n) => n.node_type === 1)
              .map((n) => (
                <div
                  key={`start-${n.id}`}
                  className="corner-label start-label tap-target"
                  onClick={() => handleSelect(n)}
                >
                  <span className="dot" style={{ background: '#2ecc71' }} />
                  {lang === 'zh-CN' ? '起点' : 'Start'}：{n.name}
                </div>
              ))}
            {nodes
              .filter((n) => n.node_type === 3)
              .map((n) => (
                <div
                  key={`end-${n.id}`}
                  className="corner-label end-label tap-target"
                  onClick={() => handleSelect(n)}
                >
                  <span className="dot" style={{ background: '#ffd700' }} />
                  {lang === 'zh-CN' ? '终点' : 'End'}：{n.name}
                </div>
              ))}
          </>
        )}
      </main>

      {footer && (
        <footer className="app-footer">
          <span className="footer-note">{footer}</span>
        </footer>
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
      {showPersons && (
        <PersonSidebar
          lang={lang}
          personVoice={personVoice}
          onClose={() => {
            setShowPersons(false)
            setPersonFocus(undefined)
          }}
          initialPersonId={personFocus}
          onOpenBattle={(nodeId) => {
            const target = nodes.find((n) => n.id === nodeId)
            if (target) handleSelect(target)
            setShowPersons(false)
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
