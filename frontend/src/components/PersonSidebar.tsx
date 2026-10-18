import { useEffect, useMemo, useRef, useState } from 'react'
import type { JSX } from 'react'
import type { PersonDetail, PersonItem } from '../types'
import { fetchPerson, fetchPersons } from '../api'
import { pinyinInitials, pinyinOf } from '../personPinyin'
import { voiceTypeFor, type VoiceGender } from '../prefs'

/** 长文本折叠阈值（前 240 字 / 前 3 行） */
const FOLD_LIMIT = 240

const T = {
  zh: {
    title: '长征人物专题',
    close: '关闭',
    total: '共 {n} 位人物',
    showing: '筛选后 {n} 位',
    searchPlaceholder: '搜索姓名 / 拼音 / 职务 / 籍贯（如 mao、mzd、湘江）',
    filters: '按长征部队筛选',
    noMatch: '没有匹配的人物，请换个关键词或筛选项',
    groupAll: '全部',
    groupCentral: '红一方面军',
    groupFront2: '红二方面军',
    groupFront4: '红四方面军',
    groupArmy25: '红二十五军',
    groupOther: '中央机关及其他',
    loading: '加载中…',
    loadFailList: '人物列表加载失败，请稍后重试',
    loadFailDetail: '人物详情加载失败，请稍后重试',
    empty: '暂无人物数据 / No figures available',
    selectTip: '请从上方列表选择人物查看详情',
    retry: '重试',
    birthday: '生卒',
    nativePlace: '籍贯',
    dutyLabel: '职务',
    troopLabel: '部队',
    unknown: '未标注',
    life: '生平简介',
    march: '长征期间主要事迹',
    evaluation: '历史评价',
    battles: '参与战役',
    noBattles: '暂无关联战役记录',
    speak: '朗读人物介绍',
    stopSpeak: '停止',
    noPortrait: '暂无肖像',
    more: '展开全文',
    less: '收起',
    voiceFail: '语音合成失败，请稍后重试 / Voice synthesis failed, please try again later.',
    emptyText: '暂无可朗读的人物介绍 / No biography available for narration.',
  },
  en: {
    title: 'Key Figures of the Long March',
    close: 'Close',
    total: '{n} figures',
    showing: '{n} matched',
    searchPlaceholder: 'Search name / pinyin / duty / native place (e.g. mao, mzd)',
    filters: 'Filter by Long March unit',
    noMatch: 'No matching figures — try another keyword or filter',
    groupAll: 'All',
    groupCentral: 'First Front Army',
    groupFront2: 'Second Front Army',
    groupFront4: 'Fourth Front Army',
    groupArmy25: '25th Army',
    groupOther: 'Central organs & others',
    loading: 'Loading…',
    loadFailList: 'Failed to load the figure list, please retry later',
    loadFailDetail: 'Failed to load the biography, please retry later',
    empty: 'No figures available',
    selectTip: 'Select a figure above to view the biography',
    retry: 'Retry',
    birthday: 'Born / Died',
    nativePlace: 'Native place',
    dutyLabel: 'Duty',
    troopLabel: 'Unit',
    unknown: 'not specified',
    life: 'Biography',
    march: 'Long March deeds',
    evaluation: 'Historical evaluation',
    battles: 'Battles engaged',
    noBattles: 'No related battle record yet',
    speak: 'Read biography',
    stopSpeak: 'Stop',
    noPortrait: 'No portrait',
    more: 'Show more',
    less: 'Show less',
    voiceFail: '语音合成失败，请稍后重试 / Voice synthesis failed, please try again later.',
    emptyText: '暂无可朗读的人物介绍 / No biography available for narration.',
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

/** 长征部队分组：由「职务 + 部队」文本推导（用于列表筛选；属展示层归类，不改库） */
type PersonGroup = 'all' | 'central' | 'front2' | 'front4' | 'army25' | 'other'

const GROUP_ORDER: PersonGroup[] = ['all', 'central', 'front2', 'front4', 'army25', 'other']

const GROUP_LABEL = {
  all: 'groupAll',
  central: 'groupCentral',
  front2: 'groupFront2',
  front4: 'groupFront4',
  army25: 'groupArmy25',
  other: 'groupOther',
} as const

/** 判定顺序：先专属番号（红二十五军／红十五军团），再四方面军、二方面军，最后中央红军总部系 */
const GROUP_RULES: [PersonGroup, RegExp][] = [
  ['army25', /红二十五军|红十五军团/],
  ['front4', /红四方面军|红三十军/],
  ['front2', /红二方面军|红六军团|红二军团/],
  ['central', /红一军团|红三军团|红五军团|红九军团|中央军委|军委纵队|军委第二野战纵队|干部团|红军总(?!前敌)/],
]

function groupOf(p: PersonItem): PersonGroup {
  const text = `${p.duty ?? ''} ${p.troop ?? ''}`
  for (const [key, re] of GROUP_RULES) if (re.test(text)) return key
  return 'other'
}

/** 默认排序：按姓名拼音（拼音索引由知识库 slug 生成；缺省时回退中文排序器） */
const NAME_COLLATOR = new Intl.Collator('zh-Hans-CN', { sensitivity: 'base' })

function pinyinSortKey(p: PersonItem): string {
  return pinyinOf(p.name) || p.name || ''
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
    <div className="lm-sect">
      <h4 className="lm-h4">{title}</h4>
      <p className={`lm-p${collapsed ? ' lm-clamp' : ''}`}>
        {collapsed ? `${text.slice(0, FOLD_LIMIT)}…` : text}
      </p>
      {needFold && (
        <button className="lm-link-btn lm-tap" onClick={() => setExpanded((v) => !v)}>
          {expanded ? `▲ ${lessLabel}` : `▼ ${moreLabel}`}
        </button>
      )}
    </div>
  )
}

/** 朗读文案：姓名 + 生卒 + 籍贯 + 生平 / 长征事迹 / 历史评价（过滤空值） */
function buildSpeech(detail: PersonDetail, lang: 'zh-CN' | 'en-US'): string {
  const zh = lang === 'zh-CN'
  const parts: string[] = [detail.name || '']
  if (detail.birth_date) parts.push(detail.birth_date)
  if (detail.native_place) parts.push(detail.native_place)
  if (detail.life_brief) parts.push(`${zh ? '生平：' : 'Life: '}${detail.life_brief}`)
  if (detail.march_story) parts.push(`${zh ? '长征事迹：' : 'Long March deeds: '}${detail.march_story}`)
  if (detail.history_evaluation) {
    parts.push(`${zh ? '历史评价：' : 'Historical evaluation: '}${detail.history_evaluation}`)
  }
  return parts
    .map((part) => part.trim())
    .filter(Boolean)
    .join(zh ? '。' : '. ')
}

export default function PersonSidebar({
  lang,
  onClose,
  initialPersonId,
  onOpenBattle,
  personVoice = 'female',
}: {
  lang: 'zh-CN' | 'en-US'
  onClose: () => void
  initialPersonId?: number
  /** 打开关联战役：路线战斗传 node_id，非路线战例 node_id 为空时按 battleId 打开 */
  onOpenBattle?: (battle: { id: number; node_id: number | null; name?: string | null }) => void
  /** 人物朗读音色：由「声音设置 → 音色 → 人物朗读」统一控制，人物界面不再单独提供切换 */
  personVoice?: VoiceGender
}): JSX.Element {
  const t = lang === 'zh-CN' ? T.zh : T.en
  const isMobile = useIsMobile()

  const [list, setList] = useState<PersonItem[]>([])
  const [total, setTotal] = useState(0)
  const [listLoading, setListLoading] = useState(true)
  const [listError, setListError] = useState('')
  const [listTick, setListTick] = useState(0)

  // 搜索 / 筛选（人物 60+ 后启用；全部在前端完成，输入即时响应）
  const [query, setQuery] = useState('')
  const [group, setGroup] = useState<PersonGroup>('all')
  const filtering = query.trim() !== '' || group !== 'all'
  const visible = useMemo(() => {
    const q = query.trim().toLowerCase().replace(/\s+/g, '')
    const matched = list.filter((p) => {
      if (group !== 'all' && groupOf(p) !== group) return false
      if (!q) return true
      // 命中范围：中文名 / 英文名 / 拼音全拼 / 拼音首字母 / 职务 / 部队 / 籍贯
      const hay = [p.name, pinyinOf(p.name), pinyinInitials(p.name), p.duty, p.troop, p.native_place]
        .filter(Boolean)
        .join(' ')
        .toLowerCase()
        .replace(/\s+/g, '')
      return hay.includes(q)
    })
    // 默认按姓名拼音排序
    return matched.sort((a, b) => NAME_COLLATOR.compare(pinyinSortKey(a), pinyinSortKey(b)))
  }, [list, group, query])

  const [selectedId, setSelectedId] = useState<number | undefined>(initialPersonId)
  const [detail, setDetail] = useState<PersonDetail | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState('')
  const [avatarFailed, setAvatarFailed] = useState(false)

  // 朗读音色跟随「声音设置」（人物朗读场景，男/女由声音设置决定）
  const voiceType = voiceTypeFor('person', personVoice)
  const [speaking, setSpeaking] = useState(false)
  const [notice, setNotice] = useState('')

  const audioRef = useRef<HTMLAudioElement | null>(null)
  const objectUrlRef = useRef<string | null>(null)
  const detailReqRef = useRef(0)
  const mountedRef = useRef(true)

  // ---------------- 列表加载 ----------------
  // 人物数量有限（当前 10 位），按用户要求不做筛选/搜索，直接整表展示，避免功能冗余与干扰
  useEffect(() => {
    let alive = true
    setListLoading(true)
    setListError('')
    fetchPersons(lang, { page_size: 100 })
      .then((res) => {
        if (!alive) return
        setList(Array.isArray(res.list) ? res.list : [])
        setTotal(typeof res.total === 'number' ? res.total : 0)
      })
      .catch(() => {
        if (!alive) return
        setList([])
        setTotal(0)
        setListError(t.loadFailList)
      })
      .finally(() => {
        if (alive) setListLoading(false)
      })
    return () => {
      alive = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lang, listTick])

  // ---------------- 音频（人物介绍朗读） ----------------
  function stopSpeak() {
    const audio = audioRef.current
    if (audio) {
      audio.onended = null
      audio.onerror = null
      audio.pause()
      audioRef.current = null
    }
    if (objectUrlRef.current) {
      URL.revokeObjectURL(objectUrlRef.current)
      objectUrlRef.current = null
    }
    setSpeaking(false)
  }

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
      const audio = audioRef.current
      if (audio) {
        audio.onended = null
        audio.onerror = null
        audio.pause()
        audioRef.current = null
      }
      if (objectUrlRef.current) {
        URL.revokeObjectURL(objectUrlRef.current)
        objectUrlRef.current = null
      }
    }
  }, [])

  // 音色设置变化 / 选中人物 / 语言变化时停止朗读，避免叠音
  useEffect(() => {
    stopSpeak()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [voiceType, selectedId, lang])

  async function toggleSpeak() {
    if (speaking) {
      stopSpeak()
      return
    }
    if (!detail) return
    const text = buildSpeech(detail, lang)
    if (!text.trim()) {
      setNotice(t.emptyText)
      return
    }
    setNotice('')
    setSpeaking(true)
    try {
      const resp = await fetch('/api/tts/speak', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text, voice_type: voiceType, lang }),
      })
      if (!resp.ok) throw new Error(`tts ${resp.status}`)
      const blob = await resp.blob()
      if (!blob || blob.size === 0) throw new Error('tts empty audio')
      const url = URL.createObjectURL(blob)
      objectUrlRef.current = url
      const audio = new Audio(url)
      audioRef.current = audio
      audio.onended = () => stopSpeak()
      audio.onerror = () => {
        setNotice(t.voiceFail)
        stopSpeak()
      }
      await audio.play()
    } catch {
      setNotice(t.voiceFail)
      stopSpeak()
    }
  }

  // ---------------- 详情加载 ----------------
  function openPerson(personId: number) {
    setSelectedId(personId)
    setAvatarFailed(false)
    setDetailError('')
    setDetailLoading(true)
    setNotice('')
    stopSpeak()
    const reqId = detailReqRef.current + 1
    detailReqRef.current = reqId
    fetchPerson(personId, lang)
      .then((data) => {
        if (detailReqRef.current !== reqId) return
        setDetail(data)
      })
      .catch(() => {
        if (detailReqRef.current !== reqId) return
        setDetail(null)
        setDetailError(t.loadFailDetail)
      })
      .finally(() => {
        if (detailReqRef.current === reqId) setDetailLoading(false)
      })
  }

  // 首次进入定位人物；语言切换后按新语言重取详情
  useEffect(() => {
    const target = initialPersonId ?? selectedId
    if (target !== undefined && target !== null) openPerson(target)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialPersonId, lang])

  // ---------------- 重置筛选（功能已移除，保留说明） ----------------
  // 人物数量有限，按用户要求取消筛选/搜索；列表直接整表展示。

  return (
    <div className="person-sidebar lm-person">
      <div className="detail-head lm-head">
        <h2 className="lm-title">{t.title}</h2>
        <div className="lm-head-actions">
          <button className="close-btn lm-close lm-tap" onClick={onClose} aria-label={t.close}>
            ✕ {t.close}
          </button>
        </div>
      </div>

      <p className="lm-count">
        {listLoading
          ? t.loading
          : `${t.total.replace('{n}', String(total))}${
              filtering ? ` · ${t.showing.replace('{n}', String(visible.length))}` : ''
            }`}
      </p>

      <div className="lm-tools">
        <input
          className="lm-search lm-tap"
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={t.searchPlaceholder}
          aria-label={t.searchPlaceholder}
        />
        <div className="lm-chips" role="group" aria-label={t.filters}>
          {GROUP_ORDER.map((g) => (
            <button
              key={g}
              type="button"
              className={`lm-chip lm-tap${group === g ? ' is-on' : ''}`}
              onClick={() => setGroup(g)}
              aria-pressed={group === g}
            >
              {t[GROUP_LABEL[g]]}
            </button>
          ))}
        </div>
      </div>

      <div className="person-layout">
        <div className="lm-list-pane">
          {listError ? (
            <div>
              <p className="lm-error">{listError}</p>
              <button className="lm-btn lm-tap" onClick={() => setListTick((v) => v + 1)}>
                {t.retry}
              </button>
            </div>
          ) : listLoading && list.length === 0 ? (
            <p className="lm-state">{t.loading}</p>
          ) : list.length === 0 ? (
            <p className="lm-empty">{t.empty}</p>
          ) : visible.length === 0 ? (
            <p className="lm-empty">{t.noMatch}</p>
          ) : (
            <ul className="lm-list">
              {visible.map((person) => (
                <li key={person.id}>
                  <button
                    className={`lm-card lm-tap${selectedId === person.id ? ' is-active' : ''}`}
                    onClick={() => openPerson(person.id)}
                    aria-pressed={selectedId === person.id}
                  >
                    <span className="lm-card-name">{person.name}</span>
                    <span className="lm-card-meta">
                      {[person.duty, person.troop].filter(Boolean).join(' · ') || t.unknown}
                    </span>
                    <span className="lm-card-meta">{person.birth_date || t.unknown}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="lm-detail-pane">
          {detailLoading && !detail ? (
            <p className="lm-state">{t.loading}</p>
          ) : detailError ? (
            <div>
              <p className="lm-error">{detailError}</p>
              {selectedId !== undefined && (
                <button className="lm-btn lm-tap" onClick={() => openPerson(selectedId)}>
                  {t.retry}
                </button>
              )}
            </div>
          ) : !detail ? (
            <p className="lm-state">{t.selectTip}</p>
          ) : (
            <>
              {detail.avatar_url && !avatarFailed ? (
                <img
                  className="lm-portrait"
                  src={detail.avatar_url}
                  alt={detail.name}
                  loading="lazy"
                  onError={() => setAvatarFailed(true)}
                />
              ) : (
                <div className="lm-portrait-fallback" aria-hidden="true">
                  {detail.name.slice(0, 1)}
                  <small>{t.noPortrait}</small>
                </div>
              )}

              <h3 className="lm-person-name">{detail.name}</h3>
              <p className="lm-person-meta">
                {t.birthday}: {detail.birth_date || t.unknown} · {t.nativePlace}:{' '}
                {detail.native_place || t.unknown}
                <br />
                {t.dutyLabel}: {detail.duty || t.unknown} · {t.troopLabel}: {detail.troop || t.unknown}
              </p>

              <div className="lm-voice-row">
                <button
                  className={`lm-btn lm-tap${speaking ? ' is-playing' : ''}`}
                  onClick={toggleSpeak}
                  aria-pressed={speaking}
                >
                  {speaking ? `🔇 ${t.stopSpeak}` : `🔊 ${t.speak}`}
                </button>
                {/* 朗读音色由「声音设置 → 音色」统一控制，此处不再提供音色切换，避免干扰 */}
              </div>
              {notice && <p className="lm-notice">{notice}</p>}

              <Foldable
                title={t.life}
                text={detail.life_brief}
                defaultExpanded={!isMobile}
                moreLabel={t.more}
                lessLabel={t.less}
              />
              <Foldable
                title={t.march}
                text={detail.march_story}
                defaultExpanded={!isMobile}
                moreLabel={t.more}
                lessLabel={t.less}
              />
              <Foldable
                title={t.evaluation}
                text={detail.history_evaluation}
                defaultExpanded={!isMobile}
                moreLabel={t.more}
                lessLabel={t.less}
              />

              <div className="lm-sect">
                <h4 className="lm-h4">{t.battles}</h4>
                {detail.battles && detail.battles.length > 0 ? (
                  <div className="lm-battles">
                    {detail.battles.map((battle) => (
                      <button
                        key={battle.id}
                        className="lm-battle-chip lm-tap"
                        onClick={() => onOpenBattle?.(battle)}
                      >
                        ⚔ {battle.name || `${lang === 'zh-CN' ? '战斗' : 'Battle'} ${battle.id}`}
                      </button>
                    ))}
                  </div>
                ) : (
                  <p className="lm-state">{t.noBattles}</p>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
