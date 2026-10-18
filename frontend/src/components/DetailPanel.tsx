import { useEffect, useRef, useState } from 'react'
import type { JSX } from 'react'
import type { BattleDetail, BattleImage, BattleMovie, MapNode, Poem } from '../types'
import { fetchBattle, fetchBattleById, fetchBattleImages, fetchBattleMovies, generatePoemAudio } from '../api'
import { voiceTypeFor, type VoiceGender } from '../prefs'
import RouteSchematic from './RouteSchematic'
import '../person.css'

/** 长文本折叠阈值（前 240 字 / 前 3 行） */
const FOLD_LIMIT = 240

/** 关联人物默认展示上限：超出时收起，点击后展开全部 */
const RELATED_LIMIT = 10

type SubMode = 'zh' | 'en' | 'off'

interface PlayItem {
  key: string
  label: string
  kind: 'narrate' | 'poem'
  text: string
  poem?: Poem
}

const T = {
  zh: {
    close: '关闭',
    loading: '加载中…',
    loadFail: '内容加载失败，请稍后重试',
    retry: '重试',
    empty: '暂无该战斗点的史料内容',
    notBattle: '该点位为非战斗节点，暂无战斗详情',
    unknown: '不详',
    period: '时间',
    enemy: '敌军兵力',
    ours: '红军兵力',
    enemyEquip: '敌军装备',
    ourEquip: '红军装备',
    story: '故事梗概',
    process: '战斗过程',
    significance: '历史意义',
    playNarrate: '播放讲解',
    stopNarrate: '停止讲解',
    narrateLabel: '战斗讲解',
    continuous: '连续播放',
    stopContinuous: '停止播放',
    nowPlaying: '正在播放',
    poems: '毛泽东诗词',
    playPoem: '朗读',
    stopPoem: '停止',
    images: '历史配图 / 作战示意图',
    imageAlt: '历史配图',
    imageFail: '图片加载失败',
    noCopyright: '版权：未标注',
    noImages: '暂无历史配图 / No historical images yet',
    videos: '红色电影片段',
    noVideos: '暂无影像素材 / No video material yet',
    playClip: '播放片段',
    videoUnsupported: '您的浏览器不支持视频播放',
    subtitle: '字幕：',
    subZh: '中文',
    subEn: 'English',
    subOff: '关闭',
    related: '关联人物',
    more: '展开全文',
    less: '收起',
    showAllRelated: '展开全部关联人物（共 {n} 位）',
    voiceFail: '语音合成失败，请稍后重试 / Voice synthesis failed, please try again later.',
    autoplayBlocked: '浏览器阻止了自动播放，请再次点击播放按钮 / Autoplay blocked, please tap play again.',
    emptyText: '暂无可朗读的文本 / No text available for narration.',
  },
  en: {
    close: 'Close',
    loading: 'Loading…',
    loadFail: 'Failed to load content, please retry later',
    retry: 'Retry',
    empty: 'No historical record for this site yet',
    notBattle: 'This site is not a battle node',
    unknown: 'unknown',
    period: 'Period',
    enemy: 'Enemy strength',
    ours: 'Red Army strength',
    enemyEquip: 'Enemy equipment',
    ourEquip: 'Red Army equipment',
    story: 'Summary',
    process: 'Battle Process',
    significance: 'Historical Significance',
    playNarrate: 'Play narration',
    stopNarrate: 'Stop narration',
    narrateLabel: 'Battle narration',
    continuous: 'Continuous play',
    stopContinuous: 'Stop',
    nowPlaying: 'Now playing',
    poems: "Mao Zedong's Poems",
    playPoem: 'Read aloud',
    stopPoem: 'Stop',
    images: 'Historical images / schematic',
    imageAlt: 'Historical image',
    imageFail: 'Image failed to load',
    noCopyright: 'Copyright: not specified',
    noImages: '暂无历史配图 / No historical images yet',
    videos: 'Revolutionary film clips',
    noVideos: '暂无影像素材 / No video material yet',
    playClip: 'Play clip',
    videoUnsupported: 'Your browser does not support video playback',
    subtitle: 'Subtitles: ',
    subZh: '中文',
    subEn: 'English',
    subOff: 'Off',
    related: 'Related figures',
    more: 'Show more',
    less: 'Show less',
    showAllRelated: 'Show all related figures ({n})',
    voiceFail: '语音合成失败，请稍后重试 / Voice synthesis failed, please try again later.',
    autoplayBlocked: '浏览器阻止了自动播放，请再次点击播放按钮 / Autoplay blocked, please tap play again.',
    emptyText: '暂无可朗读的文本 / No text available for narration.',
  },
} as const

/** 响应式断点：≤768px 视为手机端（与 App.tsx 保持一致） */
function useIsMobile(): boolean {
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

function clamp01(value: number): number {
  if (!Number.isFinite(value)) return 1
  return Math.min(1, Math.max(0, value))
}

/** 长文本折叠段：PC 默认展开、移动端默认折叠（前 3 行 / 前 240 字） */
function Foldable({
  title,
  text,
  defaultExpanded,
  moreLabel,
  lessLabel,
}: {
  title: string
  text: string | null | undefined
  defaultExpanded: boolean
  moreLabel: string
  lessLabel: string
}): JSX.Element | null {
  const [expanded, setExpanded] = useState(defaultExpanded)

  useEffect(() => {
    setExpanded(defaultExpanded)
  }, [defaultExpanded, text])

  if (!text || !text.trim()) return null

  const lineCount = text.split('\n').length
  const needFold = text.length > FOLD_LIMIT || lineCount >= 4
  const collapsed = !expanded && needFold

  return (
    <section className="lm-section">
      <h3 className="lm-h3">{title}</h3>
      <p className={`lm-p${collapsed ? ' lm-clamp' : ''}`}>
        {collapsed ? `${text.slice(0, FOLD_LIMIT)}…` : text}
      </p>
      {needFold && (
        <button className="lm-link-btn lm-tap" onClick={() => setExpanded((v) => !v)}>
          {expanded ? `▲ ${lessLabel}` : `▼ ${moreLabel}`}
        </button>
      )}
    </section>
  )
}

export default function DetailPanel({
  node,
  battleId,
  title,
  lang,
  onClose,
  battleVoice,
  poemVoice,
  narrateVolume,
  onOpenPerson,
}: {
  node: MapNode
  /** 非路线战例：按战斗主键加载（此时忽略 node 的战例数据，仅用于面板结构） */
  battleId?: number
  /** 面板标题覆盖（非路线战例使用战例名，而非点位名） */
  title?: string
  lang: 'zh-CN' | 'en-US'
  onClose: () => void
  /** 战斗讲解音色（前台「声音设置 → 音色」，按场景设置） */
  battleVoice: VoiceGender
  /** 诗词朗诵音色（前台「声音设置 → 音色」，按场景设置） */
  poemVoice: VoiceGender
  narrateVolume: number
  onOpenPerson?: (personId: number) => void
}): JSX.Element {
  const t = lang === 'zh-CN' ? T.zh : T.en
  const isMobile = useIsMobile()

  const [detail, setDetail] = useState<BattleDetail | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [reloadTick, setReloadTick] = useState(0)
  const [images, setImages] = useState<BattleImage[]>([])
  const [movies, setMovies] = useState<BattleMovie[]>([])
  const [failedImages, setFailedImages] = useState<Record<number, boolean>>({})
  const [lightbox, setLightbox] = useState<BattleImage | null>(null)
  const [activeMovie, setActiveMovie] = useState<BattleMovie | null>(null)
  const [subMode, setSubMode] = useState<SubMode>(lang === 'zh-CN' ? 'zh' : 'en')

  // 语音状态
  const [playingKey, setPlayingKey] = useState<string | null>(null)
  const [playLabel, setPlayLabel] = useState('')
  const [continuous, setContinuous] = useState(false)
  const [notice, setNotice] = useState('')
  /** 关联人物是否展开全部（默认仅展示前 RELATED_LIMIT 位） */
  const [showAllRelated, setShowAllRelated] = useState(false)

  const mountedRef = useRef(true)
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const objectUrlsRef = useRef<string[]>([])
  const queueRef = useRef<PlayItem[]>([])
  // 静态音轨缓存：键为 `${poemId}:${音色}`，音色切换后不会误用上一次的音轨
  const poemAudioRef = useRef<Record<string, string>>({})
  const videoRef = useRef<HTMLVideoElement | null>(null)
  const playItemRef = useRef<(item: PlayItem, retry?: boolean) => void>(() => {})

  // ---------------- 音频基础设施 ----------------
  function stopAudio(keepQueue = false) {
    if (!keepQueue) queueRef.current = []
    const audio = audioRef.current
    if (audio) {
      audio.onended = null
      audio.onerror = null
      audio.pause()
      audioRef.current = null
    }
    objectUrlsRef.current.forEach((url) => URL.revokeObjectURL(url))
    objectUrlsRef.current = []
    setPlayingKey(null)
    setPlayLabel('')
    setContinuous(false)
  }

  async function ttsBlobUrl(text: string, voiceType: string): Promise<string> {
    const resp = await fetch('/api/tts/speak', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, voice_type: voiceType, lang }),
    })
    if (!resp.ok) throw new Error(`tts ${resp.status}`)
    const blob = await resp.blob()
    if (!blob || blob.size === 0) throw new Error('tts empty audio')
    const url = URL.createObjectURL(blob)
    objectUrlsRef.current.push(url)
    return url
  }

  /**
   * 音轨优先级（按「声音设置」里「诗词朗诵」场景选择的音色决定）：
   *  - 男声（默认）：poem.audio_url 静态音轨 → generatePoemAudio 生成并落库 → 即时 TTS；
   *  - 女声：库中静态音轨是男声录制版，不适用 → 直接即时 TTS（服务端按「文本+音色」缓存，
   *    同一首诗重复播放不会重复合成）。
   */
  async function resolveSource(item: PlayItem, forceTts: boolean): Promise<string> {
    if (item.kind === 'poem' && item.poem && !forceTts) {
      const poem = item.poem
      const cacheKey = `${poem.id}:${poemVoice}`
      const remembered = poemAudioRef.current[cacheKey]
      if (remembered) return remembered
      if (poemVoice === 'male') {
        if (poem.audio_url) {
          poemAudioRef.current[cacheKey] = poem.audio_url
          return poem.audio_url
        }
        try {
          const generated = await generatePoemAudio(poem.id, {
            lang,
            voice: voiceTypeFor('poem', 'male'),
          })
          if (generated && generated.audio_url) {
            poemAudioRef.current[cacheKey] = generated.audio_url
            return generated.audio_url
          }
        } catch {
          /* 生成失败 → 回退即时 TTS */
        }
      }
    }
    const voiceType =
      item.kind === 'poem' ? voiceTypeFor('poem', poemVoice) : voiceTypeFor('battle', battleVoice)
    return ttsBlobUrl(item.text, voiceType)
  }

  async function playItem(item: PlayItem, retry = false) {
    if (!item.text || !item.text.trim()) {
      setNotice(t.emptyText)
      return
    }
    const previous = audioRef.current
    if (previous) {
      previous.onended = null
      previous.onerror = null
      previous.pause()
      audioRef.current = null
    }
    objectUrlsRef.current.forEach((url) => URL.revokeObjectURL(url))
    objectUrlsRef.current = []
    setPlayingKey(item.key)
    setPlayLabel(item.label)
    if (!retry) setNotice('')

    let src = ''
    try {
      src = await resolveSource(item, retry)
    } catch {
      queueRef.current = []
      setNotice(t.voiceFail)
      setPlayingKey(null)
      setPlayLabel('')
      setContinuous(false)
      return
    }
    if (!mountedRef.current) return

    const audio = new Audio(src)
    audio.volume = clamp01(narrateVolume)
    audio.preload = 'auto'
    audioRef.current = audio

    audio.onended = () => {
      if (audioRef.current === audio) audioRef.current = null
      const next = queueRef.current.shift()
      if (next && mountedRef.current) {
        playItemRef.current(next, false)
      } else {
        setPlayingKey(null)
        setPlayLabel('')
        setContinuous(false)
      }
    }
    audio.onerror = () => {
      if (audioRef.current === audio) audioRef.current = null
      if (!retry) {
        // 静态音轨可能失效：回退即时 TTS 再试一次
        playItemRef.current(item, true)
        return
      }
      queueRef.current = []
      setNotice(t.voiceFail)
      setPlayingKey(null)
      setPlayLabel('')
      setContinuous(false)
    }

    try {
      await audio.play()
    } catch {
      if (audioRef.current === audio) audioRef.current = null
      if (!retry) {
        playItemRef.current(item, true)
        return
      }
      queueRef.current = []
      setNotice(t.autoplayBlocked)
      setPlayingKey(null)
      setPlayLabel('')
      setContinuous(false)
    }
  }

  useEffect(() => {
    playItemRef.current = playItem
  })

  // 卸载：停止音频并回收 blob URL，避免叠音
  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
      queueRef.current = []
      const audio = audioRef.current
      if (audio) {
        audio.onended = null
        audio.onerror = null
        audio.pause()
        audioRef.current = null
      }
      objectUrlsRef.current.forEach((url) => URL.revokeObjectURL(url))
      objectUrlsRef.current = []
    }
  }, [])

  // 音量跟随设置面板
  useEffect(() => {
    if (audioRef.current) audioRef.current.volume = clamp01(narrateVolume)
  }, [narrateVolume])

  // ---------------- 数据加载 ----------------
  useEffect(() => {
    stopAudio()
    setNotice('')
    setDetail(null)
    setShowAllRelated(false) // 切换战斗时关联人物回到收起态
    setImages([])
    setMovies([])
    setFailedImages({})
    setLightbox(null)
    setActiveMovie(null)
    setError('')
    setSubMode(lang === 'zh-CN' ? 'zh' : 'en')
    if (node.node_type !== 2) {
      setLoading(false)
      return
    }

    let alive = true
    setLoading(true)
    // 非路线战例没有点位：按 battleId 调 /api/battle/by-id
    const loader = battleId ? fetchBattleById(battleId, lang) : fetchBattle(node.id, lang)
    loader
      .then((data) => {
        if (!alive) return
        setDetail(data)
        setImages(Array.isArray(data.images) ? data.images : [])
        setMovies(Array.isArray(data.movies) ? data.movies : [])
      })
      .catch(() => {
        if (alive) setError(t.loadFail)
      })
      .finally(() => {
        if (alive) setLoading(false)
      })

    // 配图 / 影像独立接口（仅路线战斗有点位，非路线战例使用内置数据）
    if (!battleId) {
      fetchBattleImages(node.id)
        .then((res) => {
          if (alive && Array.isArray(res.images)) setImages(res.images as BattleImage[])
        })
        .catch(() => {
          /* 忽略：已有内置配图兜底 */
        })
      fetchBattleMovies(node.id)
        .then((res) => {
          if (alive && Array.isArray(res.movies)) setMovies(res.movies)
        })
        .catch(() => {
          /* 忽略：已有内置片段兜底 */
        })
    }

    return () => {
      alive = false
      stopAudio()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [node.id, node.node_type, lang, reloadTick, battleId])

  // ---------------- 字幕模式 ----------------
  function applySubtitle(mode: SubMode) {
    const video = videoRef.current
    if (!video) return
    const tracks = video.textTracks
    if (!tracks || tracks.length === 0) return
    let matched = false
    for (let i = 0; i < tracks.length; i += 1) {
      const track = tracks[i]
      if (!track) continue
      const code = (track.language || '').toLowerCase()
      const isZh = code.indexOf('zh') === 0 || track.label === '中文'
      const want = mode !== 'off' && (mode === 'zh' ? isZh : !isZh)
      if (want) matched = true
      track.mode = mode === 'off' ? 'disabled' : want ? 'showing' : 'hidden'
    }
    // 目标语言字幕缺失时退化为显示现有字幕，避免出现“切换后无字幕”
    if (mode !== 'off' && !matched) {
      const first = tracks[0]
      if (first) first.mode = 'showing'
    }
  }

  useEffect(() => {
    if (activeMovie) applySubtitle(subMode)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [subMode, activeMovie])

  // ---------------- 播放动作 ----------------
  function narrateItem(): PlayItem | null {
    if (!detail) return null
    const zh = lang === 'zh-CN'
    const pieces = zh
      ? [
          node.name || '',
          `红军兵力${detail.our_troop_num || t.unknown}，敌军兵力${detail.enemy_troop_num || t.unknown}。`,
          detail.story_summary || '',
          detail.battle_process || '',
          detail.battle_significance || '',
        ]
      : [
          node.name || '',
          `Red Army strength: ${detail.our_troop_num || t.unknown}; enemy strength: ${detail.enemy_troop_num || t.unknown}.`,
          detail.story_summary || '',
          detail.battle_process || '',
          detail.battle_significance || '',
        ]
    const text = pieces.filter((piece) => piece && piece.trim()).join(zh ? '' : ' ')
    if (!text.trim()) return null
    return { key: 'narrate', label: t.narrateLabel, kind: 'narrate', text }
  }

  function poemItems(): PlayItem[] {
    const poems = detail?.poems ?? []
    return poems.map((poem) => ({
      key: `poem-${poem.id}`,
      label: poem.title,
      kind: 'poem' as const,
      text: `${poem.title}。${poem.content}`,
      poem,
    }))
  }

  function toggleNarrate() {
    if (playingKey === 'narrate') {
      stopAudio()
      return
    }
    const item = narrateItem()
    if (!item) {
      setNotice(t.emptyText)
      return
    }
    queueRef.current = []
    void playItem(item)
  }

  function togglePoem(poem: Poem) {
    const key = `poem-${poem.id}`
    if (playingKey === key) {
      stopAudio()
      return
    }
    queueRef.current = []
    void playItem({ key, label: poem.title, kind: 'poem', text: `${poem.title}。${poem.content}`, poem })
  }

  /** 连续播放：讲解结束后自动接着播第一首诗（其后依次续播） */
  function toggleContinuous() {
    if (playingKey) {
      stopAudio()
      return
    }
    const head = narrateItem()
    if (!head) {
      setNotice(t.emptyText)
      return
    }
    queueRef.current = poemItems()
    setContinuous(true)
    void playItem(head)
  }

  const related = detail?.related_persons ?? []
  const poems = detail?.poems ?? []

  return (
    <div className="detail-panel lm-detail">
      <div className="detail-head lm-head">
        <h2 className="lm-title">{title || node.name}</h2>
        <button className="close-btn lm-close lm-tap" onClick={onClose} aria-label={t.close}>
          ✕ {t.close}
        </button>
      </div>

      {node.brief && <p className="lm-brief">{node.brief}</p>}

      {node.node_type !== 2 ? (
        <p className="lm-state">{t.notBattle}</p>
      ) : loading && !detail ? (
        <p className="lm-state">{t.loading}</p>
      ) : error && !detail ? (
        <div>
          <p className="lm-error">{error}</p>
          <button className="lm-btn lm-tap" onClick={() => setReloadTick((v) => v + 1)}>
            {t.retry}
          </button>
        </div>
      ) : !detail ? (
        <p className="lm-state">{t.empty}</p>
      ) : (
        <div className="lm-body">
          <p className="lm-period">
            {t.period}: {detail.battle_start_date || t.unknown} ~ {detail.battle_end_date || t.unknown}
          </p>

          <div className="lm-play-row">
            <button
              className={`lm-btn lm-tap${playingKey === 'narrate' ? ' is-playing' : ''}`}
              onClick={toggleNarrate}
              aria-pressed={playingKey === 'narrate'}
            >
              {playingKey === 'narrate' ? `⏸ ${t.stopNarrate}` : `🔊 ${t.playNarrate}`}
              {/* 讲解音色由「声音设置 → 音色」统一控制，此处不再显示音色，避免干扰 */}
            </button>
            <button
              className={`lm-btn ghost lm-tap${continuous && playingKey ? ' is-playing' : ''}`}
              onClick={toggleContinuous}
            >
              {continuous && playingKey ? `⏸ ${t.stopContinuous}` : `⏭ ${t.continuous}`}
            </button>
          </div>

          {playingKey && (
            <p className="lm-playing-tip">
              {t.nowPlaying}：{playLabel}
            </p>
          )}
          {notice && <p className="lm-notice">{notice}</p>}

          <Foldable
            title={t.story}
            text={detail.story_summary}
            defaultExpanded={!isMobile}
            moreLabel={t.more}
            lessLabel={t.less}
          />

          <section className="lm-section">
            <h3 className="lm-h3">{lang === 'zh-CN' ? '敌我态势' : 'Forces & Equipment'}</h3>
            <div className="lm-forces">
              <div className="lm-force-item">
                <strong>{t.enemy}</strong>
                {detail.enemy_troop_num || t.unknown}
              </div>
              <div className="lm-force-item">
                <strong>{t.ours}</strong>
                {detail.our_troop_num || t.unknown}
              </div>
              <div className="lm-force-item">
                <strong>{t.enemyEquip}</strong>
                {detail.enemy_equipment || t.unknown}
              </div>
              <div className="lm-force-item">
                <strong>{t.ourEquip}</strong>
                {detail.our_equipment || t.unknown}
              </div>
            </div>
          </section>

          <Foldable
            title={t.process}
            text={detail.battle_process}
            defaultExpanded={!isMobile}
            moreLabel={t.more}
            lessLabel={t.less}
          />

          <Foldable
            title={t.significance}
            text={detail.battle_significance}
            defaultExpanded={!isMobile}
            moreLabel={t.more}
            lessLabel={t.less}
          />

          <section className="lm-section">
            <h3 className="lm-h3">🖼 {t.images}</h3>
            {images.length === 0 ? (
              <p className="lm-empty">{t.noImages}</p>
            ) : (
              <div className="lm-images">
                {images.map((image) => (
                  <div className="lm-image-card" key={image.id}>
                    {failedImages[image.id] ? (
                      <p className="lm-image-meta">{t.imageFail}</p>
                    ) : (
                      <button
                        className="lm-image-btn lm-tap"
                        onClick={() => setLightbox(image)}
                        aria-label={`${t.images}: ${image.name ?? ''}`}
                      >
                        <img
                          className="lm-image"
                          src={image.url}
                          alt={image.name || t.imageAlt}
                          loading="lazy"
                          onError={() =>
                            setFailedImages((prev) => ({ ...prev, [image.id]: true }))
                          }
                        />
                      </button>
                    )}
                    <div className="lm-image-meta">
                      {image.name && <div className="lm-image-name">{image.name}</div>}
                      {image.desc && <div>{image.desc}</div>}
                      <span className="lm-copyright">
                        {image.copyright ? `© ${image.copyright}` : t.noCopyright}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
            {!battleId && <RouteSchematic node={node} lang={lang} />}
          </section>

          {poems.length > 0 && (
            <section className="lm-section">
              <h3 className="lm-h3">📜 {t.poems}</h3>
              {poems.map((poem) => (
                <div className="lm-poem" key={poem.id}>
                  <div className="lm-poem-head">
                    <strong>{poem.title}</strong>
                    <button
                      className={`lm-btn small lm-tap${playingKey === `poem-${poem.id}` ? ' is-playing' : ''}`}
                      onClick={() => togglePoem(poem)}
                      aria-pressed={playingKey === `poem-${poem.id}`}
                    >
                      {playingKey === `poem-${poem.id}` ? `⏸ ${t.stopPoem}` : `🔊 ${t.playPoem}`}
                    </button>
                  </div>
                  <pre className="lm-poem-content">{poem.content}</pre>
                  {poem.note && <p className="lm-poem-note">{poem.note}</p>}
                </div>
              ))}
            </section>
          )}

          <section className="lm-section">
            <h3 className="lm-h3">🎬 {t.videos}</h3>
            {movies.length === 0 ? (
              <p className="lm-empty">{t.noVideos}</p>
            ) : (
              movies.map((movie) => (
                <div className="lm-movie" key={movie.id}>
                  <strong className="lm-movie-title">{movie.title}</strong>
                  {movie.desc && <p className="lm-movie-desc">{movie.desc}</p>}
                  <button
                    className="lm-btn lm-tap"
                    onClick={() => {
                      setSubMode(lang === 'zh-CN' ? 'zh' : 'en')
                      setActiveMovie(movie)
                    }}
                  >
                    ▶ {t.playClip}
                  </button>
                </div>
              ))
            )}
          </section>

          {related.length > 0 && (
            <section className="lm-section">
              <h3 className="lm-h3">👥 {t.related}</h3>
              <div className="lm-related">
                {(showAllRelated ? related : related.slice(0, RELATED_LIMIT)).map((person) => (
                  <button
                    key={person.id}
                    className="lm-related-chip lm-tap"
                    onClick={() => onOpenPerson?.(person.id)}
                  >
                    {person.name}
                    {(person.duty || person.troop) && (
                      <small>{[person.duty, person.troop].filter(Boolean).join(' · ')}</small>
                    )}
                  </button>
                ))}
              </div>
              {/* 超出上限时收起：默认只显示前 RELATED_LIMIT 位，点击展开全部 */}
              {related.length > RELATED_LIMIT && (
                <button
                  className="lm-link-btn lm-tap"
                  onClick={() => setShowAllRelated((v) => !v)}
                  aria-expanded={showAllRelated}
                >
                  {showAllRelated
                    ? `▲ ${t.less}`
                    : `▼ ${t.showAllRelated.replace('{n}', String(related.length))}`}
                </button>
              )}
            </section>
          )}
        </div>
      )}

      {lightbox && (
        <div className="lm-lightbox" onClick={() => setLightbox(null)}>
          <div className="lm-lightbox-body" onClick={(e) => e.stopPropagation()}>
            <div className="lm-lightbox-head">
              <h3 className="lm-title">{lightbox.name || t.imageAlt}</h3>
              <button
                className="close-btn lm-close lm-tap"
                onClick={() => setLightbox(null)}
                aria-label={t.close}
              >
                ✕ {t.close}
              </button>
            </div>
            <img
              className="lm-lightbox-img"
              src={lightbox.url}
              alt={lightbox.name || t.imageAlt}
              loading="lazy"
            />
            <div className="lm-lightbox-cap">
              {lightbox.desc && <div>{lightbox.desc}</div>}
              <span className="lm-copyright">
                {lightbox.copyright ? `© ${lightbox.copyright}` : t.noCopyright}
              </span>
            </div>
          </div>
        </div>
      )}

      {activeMovie && (
        <div className="movie-modal lm-movie-modal" onClick={() => setActiveMovie(null)}>
          <div className="movie-modal-body lm-movie-body" onClick={(e) => e.stopPropagation()}>
            <div className="detail-head lm-head">
              <h2 className="lm-title">{activeMovie.title}</h2>
              <button
                className="close-btn lm-close lm-tap"
                onClick={() => setActiveMovie(null)}
                aria-label={t.close}
              >
                ✕ {t.close}
              </button>
            </div>
            {activeMovie.desc && <p className="lm-movie-desc">{activeMovie.desc}</p>}
            <video
              key={activeMovie.id}
              ref={videoRef}
              className="lm-video"
              src={activeMovie.url}
              poster={activeMovie.poster ?? undefined}
              controls
              autoPlay
              playsInline
              preload="metadata"
              onLoadedMetadata={() => applySubtitle(subMode)}
            >
              {activeMovie.subtitle_zh_url && (
                <track
                  kind="subtitles"
                  src={activeMovie.subtitle_zh_url}
                  srcLang="zh-CN"
                  label="中文"
                  default={subMode === 'zh'}
                />
              )}
              {activeMovie.subtitle_en_url && (
                <track
                  kind="subtitles"
                  src={activeMovie.subtitle_en_url}
                  srcLang="en-US"
                  label="English"
                  default={subMode === 'en'}
                />
              )}
              {t.videoUnsupported}
            </video>
            <div className="lm-sub-bar">
              <span className="lm-sub-label">{t.subtitle}</span>
              {(['zh', 'en', 'off'] as SubMode[]).map((mode) => (
                <button
                  key={mode}
                  className={`lm-sub-btn lm-tap${subMode === mode ? ' is-active' : ''}`}
                  onClick={() => setSubMode(mode)}
                >
                  {mode === 'zh' ? t.subZh : mode === 'en' ? t.subEn : t.subOff}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
