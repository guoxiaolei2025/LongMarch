import { type VoiceGender, type VoiceScene } from '../prefs'

/** 场景定义：与后端 voice_type 的映射由 prefs.voiceTypeFor 统一负责 */
const SCENES: { key: VoiceScene; zh: string; en: string; descZh: string; descEn: string }[] = [
  {
    key: 'battle',
    zh: '战斗讲解',
    en: 'Battle narration',
    descZh: '战斗详情「讲解」「连续播放」的音色',
    descEn: 'Voice for battle narration and continuous play',
  },
  {
    key: 'poem',
    zh: '诗词朗诵',
    en: 'Poem recital',
    descZh: '毛泽东诗词朗诵的音色',
    descEn: 'Voice for reciting Mao Zedong poems',
  },
  {
    key: 'person',
    zh: '人物朗读',
    en: 'Figure biography',
    descZh: '人物专题「朗读人物介绍」的音色',
    descEn: 'Voice for reading figure biographies',
  },
]

export default function SettingPanel({
  lang,
  bgmOn,
  onToggleBgm,
  bgmVolume,
  onBgmVolume,
  narrateVolume,
  onNarrateVolume,
  battleVoice,
  poemVoice,
  personVoice,
  onVoiceChange,
  onResetPrefs,
  onClose,
}: {
  lang: 'zh-CN' | 'en-US'
  bgmOn: boolean
  onToggleBgm: () => void
  bgmVolume: number
  onBgmVolume: (v: number) => void
  narrateVolume: number
  onNarrateVolume: (v: number) => void
  /** 三个场景各自的音色 */
  battleVoice: VoiceGender
  poemVoice: VoiceGender
  personVoice: VoiceGender
  onVoiceChange: (scene: VoiceScene, gender: VoiceGender) => void
  /** 恢复默认音频偏好（可缺省） */
  onResetPrefs?: () => void
  onClose: () => void
}) {
  const t = (zh: string, en: string) => (lang === 'zh-CN' ? zh : en)
  const current: Record<VoiceScene, VoiceGender> = {
    battle: battleVoice,
    poem: poemVoice,
    person: personVoice,
  }

  return (
    <div className="setting-panel">
      <div className="setting-head">
        <h2>{t('声音设置', 'Sound Settings')}</h2>
        <button className="close-btn" onClick={onClose}>{t('关闭', 'Close')}</button>
      </div>

      <p className="setting-desc setting-hint">
        {t('音量与音色的本机偏好，改动自动保存', 'Volume and voice are saved on this device')}
      </p>

      <div className="setting-body">
        <div className="setting-item">
          <div>
            <strong>{t('背景音乐', 'Background Music')}</strong>
            <p className="setting-desc">{t('纯音乐，循环播放；默认开启，可关闭', 'Loop ambient music; on by default, can be turned off')}</p>
          </div>
          <label className="switch">
            <input type="checkbox" checked={bgmOn} onChange={onToggleBgm} />
            <span className="slider" />
          </label>
        </div>

        <div className="setting-slider">
          <label>{t('背景音乐音量', 'BGM Volume')}: {Math.round(bgmVolume * 100)}%</label>
          <input type="range" min="0" max="100" value={Math.round(bgmVolume * 100)}
            onChange={(e) => onBgmVolume(Number(e.target.value) / 100)} />
        </div>

        <div className="setting-slider">
          <label>{t('讲解音量（含诗词、人物朗读）', 'Narration volume (poems & figures)')}: {Math.round(narrateVolume * 100)}%</label>
          <input type="range" min="0" max="100" value={Math.round(narrateVolume * 100)}
            onChange={(e) => onNarrateVolume(Number(e.target.value) / 100)} />
        </div>

        {/* 音色按场景分别设置：战斗讲解 / 诗词朗诵 / 人物朗读 */}
        <div className="setting-voice-group">
          <div className="setting-voice-head">
            <strong>{t('音色（按场景设置）', 'Voice (per scene)')}</strong>
            <p className="setting-desc">{t('三个场景可分别选择男声或女声', 'Male or female, set separately')}</p>
          </div>

          {SCENES.map((scene) => (
            <div className="setting-voice-row" key={scene.key}>
              <div className="setting-voice-label">
                <span className="setting-voice-name">{lang === 'zh-CN' ? scene.zh : scene.en}</span>
                <small>{lang === 'zh-CN' ? scene.descZh : scene.descEn}</small>
              </div>
              <div className="voice-seg" role="group" aria-label={lang === 'zh-CN' ? scene.zh : scene.en}>
                {(['female', 'male'] as VoiceGender[]).map((gender) => (
                  <button
                    key={gender}
                    type="button"
                    className={`voice-seg-btn tap-target${current[scene.key] === gender ? ' is-active' : ''}`}
                    aria-pressed={current[scene.key] === gender}
                    onClick={() => onVoiceChange(scene.key, gender)}
                  >
                    {gender === 'female' ? t('女声', 'Female') : t('男声', 'Male')}
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>

        {onResetPrefs && (
          <button className="setting-reset tap-target" onClick={onResetPrefs}>
            ↺{' '}
            {t(
              '恢复默认（音乐 15% · 讲解 100% · 战斗/人物女声 · 诗词男声）',
              'Restore defaults (music 15%, narration 100%, female battle/figure, male poems)',
            )}
          </button>
        )}
      </div>
    </div>
  )
}
