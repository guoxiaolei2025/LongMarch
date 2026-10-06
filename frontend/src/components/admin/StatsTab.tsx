// A08 学习数据统计：答题总览 + 高频错题（可切换 top 条数）
import { useCallback, useEffect, useState } from 'react'
import { adminApi } from '../../api'
import type { ExamAdminStats } from '../../types'
import { Empty, Loading, TipBar, errText, questionTypeLabel, tt, type Lang } from './common'

export default function StatsTab({ lang }: { lang: Lang }) {
  const [top, setTop] = useState('10')
  const [data, setData] = useState<ExamAdminStats | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      setData(await adminApi.examStats(Number(top)))
    } catch (e) {
      setData(null)
      setError(errText(e, lang))
    } finally {
      setLoading(false)
    }
  }, [lang, top])

  useEffect(() => {
    void load()
  }, [load])

  const errorRate = (wrong: number, answered: number) =>
    answered > 0 ? `${((wrong * 100) / answered).toFixed(1)}%` : '—'

  return (
    <div>
      <h3 className="admin-page-title">{tt(lang, '学习数据统计', 'Learning statistics')}</h3>
      <p className="admin-page-desc">
        {tt(
          lang,
          '答题人次、参与用户、题目总量与正确率总览，以及高频错题排行，可用于教学内容迭代。',
          'Overview of attempts, users, questions and accuracy, plus the most frequently missed questions.',
        )}
      </p>

      {error && <TipBar kind="error" text={error} onClose={() => setError('')} />}

      <div className="admin-toolbar">
        <span className="admin-field-label" style={{ margin: 0 }}>
          {tt(lang, '高频错题条数', 'Wrong-question count')}
        </span>
        <select className="admin-select" style={{ width: 140 }} value={top} onChange={(e) => setTop(e.target.value)}>
          <option value="10">Top 10</option>
          <option value="20">Top 20</option>
          <option value="50">Top 50</option>
        </select>
        <button className="admin-btn ghost" type="button" onClick={() => void load()} disabled={loading}>
          {tt(lang, '刷新', 'Refresh')}
        </button>
      </div>

      {loading ? (
        <Loading lang={lang} />
      ) : !data ? (
        <Empty lang={lang} />
      ) : (
        <>
          <div className="admin-cards" style={{ marginBottom: 16 }}>
            <div className="admin-card" style={{ cursor: 'default' }}>
              <span className="label">{tt(lang, '答题总人次', 'Total attempts')}</span>
              <span className="num">{data.attempts}</span>
            </div>
            <div className="admin-card" style={{ cursor: 'default' }}>
              <span className="label">{tt(lang, '参与用户数', 'Unique users')}</span>
              <span className="num">{data.users}</span>
            </div>
            <div className="admin-card" style={{ cursor: 'default' }}>
              <span className="label">{tt(lang, '题库题目数', 'Questions')}</span>
              <span className="num">{data.questions}</span>
            </div>
            <div className="admin-card" style={{ cursor: 'default' }}>
              <span className="label">{tt(lang, '总体正确率', 'Overall accuracy')}</span>
              <span className="num">{data.accuracy}%</span>
            </div>
          </div>

          <div className="admin-card-block">
            <h3>{tt(lang, '高频错题', 'Most frequently missed questions')}</h3>
            {data.high_frequency_wrong.length === 0 ? (
              <Empty lang={lang} text={tt(lang, '暂无错题数据', 'No wrong answers yet')} />
            ) : (
              <div className="admin-table-wrap">
                <table className="admin-table">
                  <thead>
                    <tr>
                      <th className="nowrap">#</th>
                      <th className="nowrap">{tt(lang, '题目ID', 'ID')}</th>
                      <th>{tt(lang, '题干', 'Question')}</th>
                      <th className="nowrap">{tt(lang, '答错次数', 'Wrong')}</th>
                      <th className="nowrap">{tt(lang, '作答次数', 'Answered')}</th>
                      <th className="nowrap">{tt(lang, '错误率', 'Error rate')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.high_frequency_wrong.map((w, i) => (
                      <tr key={w.question_id}>
                        <td className="nowrap">{i + 1}</td>
                        <td className="nowrap">{w.question_id}</td>
                        <td>{w.title || '—'}</td>
                        <td className="num">{w.wrong_count}</td>
                        <td className="num">{w.answered}</td>
                        <td className="num">{errorRate(w.wrong_count, w.answered)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div className="admin-card-block">
            <h3>{tt(lang, '分题型正确率', 'Accuracy by question type')}</h3>
            {data.by_type.length === 0 ? (
              <Empty lang={lang} />
            ) : (
              <div className="admin-table-wrap">
                <table className="admin-table">
                  <thead>
                    <tr>
                      <th className="nowrap">{tt(lang, '题型', 'Type')}</th>
                      <th className="nowrap">{tt(lang, '作答次数', 'Answered')}</th>
                      <th className="nowrap">{tt(lang, '答对次数', 'Correct')}</th>
                      <th className="nowrap">{tt(lang, '正确率', 'Accuracy')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.by_type.map((t) => (
                      <tr key={t.question_type}>
                        <td className="nowrap">{questionTypeLabel(t.question_type, lang)}</td>
                        <td className="num">{t.answered}</td>
                        <td className="num">{t.right}</td>
                        <td className="num">
                          {t.answered > 0 ? `${((t.right * 100) / t.answered).toFixed(1)}%` : '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  )
}
