// 学习统计：总答题数 / 正确数 / 错误数 / 正确率 / 错题数 + 分题型表格 + 最近 10 条作答记录

import type { JSX } from 'react'
import { fetchExamStats } from '../../api'
import type { ExamStats } from '../../types'
import { fmtTime, makeT, pct, StateBlock, typeLabel, useAsyncData, type Lang } from './shared'

const TYPE_ORDER = [1, 2, 3]

export default function StatsView(props: { lang: Lang; onBack: () => void }): JSX.Element {
  const { lang } = props
  const t = makeT(lang)
  const req = useAsyncData(() => fetchExamStats(lang), [lang])
  const stats: ExamStats | null = req.data

  const byType = stats?.by_type ?? []
  const recent = stats?.recent ?? []

  return (
    <div className="exam-view">
      <div className="exam-head">
        <div>
          <h2>{t('学习统计', 'Study statistics')}</h2>
          <div className="exam-head-sub">
            {t('个人答题数据与最近作答记录', 'Your quiz data and latest answer records')}
          </div>
        </div>
        <div className="exam-actions" style={{ marginTop: 0 }}>
          <button type="button" className="exam-close" onClick={req.reload}>
            {t('刷新', 'Refresh')}
          </button>
          <button type="button" className="exam-close" onClick={props.onBack}>
            {t('返回', 'Back')}
          </button>
        </div>
      </div>

      {req.loading ? (
        <StateBlock kind="loading" lang={lang} />
      ) : req.error ? (
        <StateBlock kind="error" lang={lang} text={req.error} onRetry={req.reload} />
      ) : !stats || (stats.answered === 0 && stats.wrong_count === 0) ? (
        <StateBlock
          kind="empty"
          lang={lang}
          text={t('还没有答题记录，先去练一题吧', 'No records yet — try a question first')}
        />
      ) : (
        <>
          <div className="exam-summary">
            <div className="exam-summary-cell">
              <b>{stats.answered}</b>
              <span>{t('总答题数', 'Answered')}</span>
            </div>
            <div className="exam-summary-cell">
              <b>{stats.right}</b>
              <span>{t('正确数', 'Correct')}</span>
            </div>
            <div className="exam-summary-cell">
              <b>{stats.wrong}</b>
              <span>{t('错误数', 'Wrong')}</span>
            </div>
            <div className="exam-summary-cell">
              <b>{pct(stats.accuracy)}</b>
              <span>{t('正确率', 'Accuracy')}</span>
            </div>
          </div>

          <div className="exam-result-box">
            <div className="exam-result-row">
              <span>{t('错题数（错题本）', 'Wrong questions in book')}</span>
              <b>{stats.wrong_count}</b>
            </div>
          </div>

          <div className="exam-section-title">{t('分题型统计', 'By question type')}</div>
          <div className="exam-table-wrap">
            <table className="exam-table">
              <thead>
                <tr>
                  <th>{t('题型', 'Type')}</th>
                  <th>{t('答题数', 'Answered')}</th>
                  <th>{t('正确数', 'Correct')}</th>
                  <th>{t('正确率', 'Accuracy')}</th>
                </tr>
              </thead>
              <tbody>
                {TYPE_ORDER.map((type) => {
                  const row = byType.find((r) => r.question_type === type)
                  const answered = row?.answered ?? 0
                  const right = row?.right ?? 0
                  return (
                    <tr key={type}>
                      <td>{typeLabel(type, lang)}</td>
                      <td>{answered}</td>
                      <td>{right}</td>
                      <td>{answered > 0 ? pct((right / answered) * 100) : '—'}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>

          <div className="exam-section-title">{t('最近作答记录（10 条）', 'Latest records (10)')}</div>
          {recent.length === 0 ? (
            <StateBlock kind="empty" lang={lang} />
          ) : (
            <ul className="exam-recent">
              {recent.map((item, i) => (
                <li key={`${item.question_id}-${item.create_time}-${i}`}>
                  <span className="exam-recent-title">{item.title}</span>
                  <span className={item.is_right === 1 ? 'ok' : 'no'}>
                    {item.is_right === 1 ? t('答对', 'Correct') : item.is_right === 0 ? t('答错', 'Wrong') : t('未判定', 'N/A')}
                  </span>
                  <span className="exam-recent-time">{fmtTime(item.create_time, lang)}</span>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </div>
  )
}
