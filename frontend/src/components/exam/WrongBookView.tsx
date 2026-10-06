// 错题本（U09）：分页错题列表 + 重练错题（答对后由后端按最新作答移出错题本）

import { useState } from 'react'
import type { JSX } from 'react'
import { fetchWrongBook, submitAnswer } from '../../api'
import type { QuizQuestion, SubmitResult, WrongItem } from '../../types'
import QuizRunner, { type QuizSummary } from './QuizRunner'
import { makeT, pct, StateBlock, typeLabel, useAsyncData, type Lang } from './shared'

const PAGE_SIZE = 10

/** 错题 → 练习题目（错题已含正确答案字段，此处仅用于判分后展示，不作为前端判分依据） */
function toQuestion(item: WrongItem): QuizQuestion {
  return {
    id: item.question_id,
    question_type: item.question_type,
    difficulty: 0,
    battle_id: item.battle_id,
    title: item.title,
    options: item.options,
  }
}

export default function WrongBookView(props: { lang: Lang; onBack: () => void }): JSX.Element {
  const { lang } = props
  const t = makeT(lang)

  const [page, setPage] = useState(1)
  const [practice, setPractice] = useState<QuizQuestion[] | null>(null)
  const [summary, setSummary] = useState<QuizSummary | null>(null)

  const req = useAsyncData(
    () => fetchWrongBook(lang, { page, page_size: PAGE_SIZE }),
    [lang, page],
  )
  const list = req.data?.list ?? []
  const total = req.data?.total ?? 0
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE))

  // ---------------- 重练流程 ----------------
  if (practice) {
    if (summary) {
      const rate = summary.total > 0 ? (summary.right / summary.total) * 100 : 0
      return (
        <div className="exam-view">
          <div className="exam-head">
            <div>
              <h2>{t('重练完成', 'Re-practice finished')}</h2>
              <div className="exam-head-sub">
                {t('答对后该题会从错题本移除', 'Correctly answered questions are removed from the wrong-answer book')}
              </div>
            </div>
            <button type="button" className="exam-close" onClick={props.onBack}>
              {t('返回', 'Back')}
            </button>
          </div>
          <div className="exam-score">
            <b>
              {summary.right}/{summary.total}
            </b>
            <span>
              {t('正确率', 'Accuracy')} {pct(rate)}
            </span>
          </div>
          <div className="exam-comment">
            {summary.right === summary.total
              ? t('全部答对，错题已清空，继续保持！', 'All correct — wrong questions cleared. Well done!')
              : t('还有错题，建议再练一遍', 'Some questions are still wrong — practise again')}
          </div>
          <div className="exam-actions center">
            <button
              type="button"
              className="exam-btn"
              onClick={() => {
                setPractice(null)
                setSummary(null)
                req.reload()
              }}
            >
              {t('返回错题本', 'Back to wrong-answer book')}
            </button>
          </div>
        </div>
      )
    }
    return (
      <QuizRunner
        lang={lang}
        title={t('重练错题', 'Re-practice wrong questions')}
        subtitle={t('答对后该题会从错题本移除', 'Correctly answered questions are removed from the wrong-answer book')}
        questions={practice}
        variant="wrong"
        onSubmit={(q: QuizQuestion, answer: string): Promise<SubmitResult> =>
          submitAnswer(q.id, answer, { lang, mode: 'practice' })
        }
        onFinish={(s) => {
          setSummary(s)
          req.reload()
        }}
        onExit={() => setPractice(null)}
      />
    )
  }

  // ---------------- 错题列表 ----------------
  return (
    <div className="exam-view">
      <div className="exam-head">
        <div>
          <h2>{t('错题本', 'Wrong-answer book')}</h2>
          <div className="exam-head-sub">
            {t('共 ', 'Total ')}
            {total}
            {t(' 道错题，可重复练习', ' wrong question(s), repeatable')}
          </div>
        </div>
        <button type="button" className="exam-close" onClick={props.onBack}>
          {t('返回', 'Back')}
        </button>
      </div>

      {req.loading ? (
        <StateBlock kind="loading" lang={lang} />
      ) : req.error ? (
        <StateBlock kind="error" lang={lang} text={req.error} onRetry={req.reload} />
      ) : list.length === 0 ? (
        <StateBlock
          kind="empty"
          lang={lang}
          text={t('暂无错题，说明你答得不错，继续保持！', 'No wrong questions yet — nice work, keep it up!')}
        />
      ) : (
        <>
          <div className="exam-actions">
            <button
              type="button"
              className="exam-btn"
              onClick={() => {
                setSummary(null)
                setPractice(list.map(toQuestion))
              }}
            >
              {t('重练本页错题', 'Re-practice this page')}
            </button>
          </div>

          <div className="exam-list" style={{ marginTop: 12 }}>
            {list.map((item) => (
              <div className="exam-card" key={item.question_id}>
                <div className="exam-card-head">
                  <span className="exam-badge">{typeLabel(item.question_type, lang)}</span>
                  <span className="exam-badge gold">
                    {t('错误', 'Wrong')} ×{item.wrong_count}
                  </span>
                </div>
                <h4>{item.title}</h4>
                <div className="exam-line bad">
                  {t('你的错选', 'Your wrong answer')}：{item.user_answer || '—'}
                </div>
                <div className="exam-line good">
                  {t('正确答案', 'Correct answer')}：{item.correct_keys.join(lang === 'zh-CN' ? '、' : ', ') || '—'}
                </div>
                {item.explain ? (
                  <div className="exam-explain">
                    {t('史料解析：', 'Explanation: ')}
                    {item.explain}
                  </div>
                ) : null}
                <div className="exam-actions">
                  <button
                    type="button"
                    className="exam-btn ghost sm"
                    onClick={() => {
                      setSummary(null)
                      setPractice([toQuestion(item)])
                    }}
                  >
                    {t('重练本题', 'Re-practice this question')}
                  </button>
                </div>
              </div>
            ))}
          </div>

          <div className="exam-pager">
            <button
              type="button"
              className="exam-btn ghost sm"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              {t('上一页', 'Previous')}
            </button>
            <span>
              {t(`第 ${page} / ${totalPages} 页`, `Page ${page} / ${totalPages}`)}
            </span>
            <button
              type="button"
              className="exam-btn ghost sm"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            >
              {t('下一页', 'Next')}
            </button>
          </div>
        </>
      )}
    </div>
  )
}
