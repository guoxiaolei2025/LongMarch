/**
 * 用户音频偏好持久化（localStorage）。
 *
 * 目的：背景音乐音量、讲解音量、以及**按场景区分的音色**（战斗讲解 / 诗词朗诵 / 人物朗读）
 * 调整后刷新页面仍生效，避免每次重载回到默认值。
 *
 * 说明：
 * - 不持久化「背景音乐开关」：浏览器自动播放策略要求首次播放必须由用户手势触发，
 *   重载后自动播放会被拒绝，故保持"每次进入默认关闭、由用户主动开启"。
 * - 所有读写均容错：隐私模式/禁用存储时静默回退默认值，不影响主流程。
 * - 兼容早期版本：旧音频数据只有一个 `maleVoice` 布尔值，读取时映射到战斗与人物两个场景。
 */

const KEY = 'lm_audio_prefs'

/** 音色性别（男女二选一，三个场景各自设置） */
export type VoiceGender = 'female' | 'male'

/** 音色场景：战斗讲解 / 诗词朗诵 / 人物朗读 */
export type VoiceScene = 'battle' | 'poem' | 'person'

export interface AudioPrefs {
  /** 背景音乐音量 0~1 */
  bgmVolume: number
  /** 讲解/朗读音量 0~1（三个场景共用音量） */
  narrateVolume: number
  /** 战斗讲解音色 */
  battleVoice: VoiceGender
  /** 诗词朗诵音色（默认男声，更贴合豪迈诗风） */
  poemVoice: VoiceGender
  /** 人物朗读音色 */
  personVoice: VoiceGender
}

/** 默认偏好：背景音乐 15%（纯氛围音乐）、讲解音量 100%；讲解/朗读女声、诗词男声 */
export const DEFAULT_AUDIO_PREFS: AudioPrefs = {
  bgmVolume: 0.15,
  narrateVolume: 1,
  battleVoice: 'female',
  poemVoice: 'male',
  personVoice: 'female',
}

/** 场景 → 后端 voice_type 的唯一映射口径（各处一律走这里，避免音色散落在组件里） */
export function voiceTypeFor(scene: VoiceScene, gender: VoiceGender): string {
  if (scene === 'poem') return gender === 'male' ? 'poem' : 'poem_female'
  return gender === 'male' ? 'narrator_male' : 'narrator'
}

function clamp01(value: unknown, fallback: number): number {
  const n = typeof value === 'number' ? value : Number(value)
  if (!Number.isFinite(n)) return fallback
  return Math.min(1, Math.max(0, n))
}

function normalizeGender(value: unknown, fallback: VoiceGender): VoiceGender {
  return value === 'male' || value === 'female' ? value : fallback
}

/** 读取音频偏好（缺失或非法值回退默认；兼容旧的单一 maleVoice 字段） */
export function loadAudioPrefs(): AudioPrefs {
  try {
    const raw = localStorage.getItem(KEY)
    if (!raw) return { ...DEFAULT_AUDIO_PREFS }
    const parsed = JSON.parse(raw) as Partial<AudioPrefs> & { maleVoice?: boolean }
    // 旧版只有一个 maleVoice 开关：映射到战斗与人物，诗词保持默认（男声）
    const legacy: VoiceGender | undefined =
      typeof parsed.maleVoice === 'boolean' ? (parsed.maleVoice ? 'male' : 'female') : undefined
    return {
      bgmVolume: clamp01(parsed.bgmVolume, DEFAULT_AUDIO_PREFS.bgmVolume),
      narrateVolume: clamp01(parsed.narrateVolume, DEFAULT_AUDIO_PREFS.narrateVolume),
      battleVoice: normalizeGender(parsed.battleVoice, legacy ?? DEFAULT_AUDIO_PREFS.battleVoice),
      poemVoice: normalizeGender(parsed.poemVoice, DEFAULT_AUDIO_PREFS.poemVoice),
      personVoice: normalizeGender(parsed.personVoice, legacy ?? DEFAULT_AUDIO_PREFS.personVoice),
    }
  } catch {
    return { ...DEFAULT_AUDIO_PREFS }
  }
}

/** 保存音频偏好（增量合并） */
export function saveAudioPrefs(patch: Partial<AudioPrefs>): void {
  try {
    const next = { ...loadAudioPrefs(), ...patch }
    localStorage.setItem(KEY, JSON.stringify(next))
  } catch {
    /* 存储不可用时忽略 */
  }
}

/** 清除音频偏好（恢复默认） */
export function clearAudioPrefs(): void {
  try {
    localStorage.removeItem(KEY)
  } catch {
    /* 忽略 */
  }
}
