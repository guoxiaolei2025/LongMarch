// 通用答题流程组件：自由练习 / 闯关研学 / 错题重练共用
// 说明：题目不含正确答案，对错一律以后端 submitAnswer 返回为准。

import { useState } from 'react'
import type { JSX } from 'react'
import type { QuizQuestion, SubmitResult } from '../../types'
import { errText, makeT, typeLabel, type Lang } from './shared'

export interface QuizAnswerRecord {
  question_id: number
  user_answer: string
}

export interface QuizSummary {
  right: number
  total: number
  answers: QuizAnswerRecord[]
}

export type QuizVariant = 'practice' | 'level' | 'wrong'

export default function QuizRunner(props: {
  lang: Lang
  title: string
  subtitle?: string
  questions: QuizQuestion[]
  variant: QuizVariant
  onSubmit: (question: QuizQuestion, answer: string) => Promise<SubmitResult>
  onFinish: (summary: QuizSummary) => void
  onExit: () => void
}): JSX.Element {
  const { lang, questions, variant } = props
  const t = makeT(lang)

  const [idx, setIdx] = useState(0)
  const [picked, setPicked] = useState<string[]>([])
  const [result, setResult] = useState<SubmitResult | null>(null)
  const [answers, setAnswers] = useState<QuizAnswerRecord[]>([])
  const [rightCount, setRightCount] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const question = questions[idx]

  function toggleOption(key: string) {
    if (!question || result || busy) return
    // 单选 / 判断：单击即选中；多选：可多选
    if (question.question_type === 2) {
      setPicked((prev) => (prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]))
    } else {
      setPicked([key])
    }
  }

  async function submit() {
    if (!question || picked.length === 0 || busy || result) return
    const answer = picked.join(',')
    setBusy(true)
    setError(null)
    try {
      const res = await props.onSubmit(question, answer)
      setResult(res)
      setAnswers((prev) => [...prev, { question_id: question.id, user_answer: answer }])
      if (res.is_right) setRightCount((c) => c + 1)
    } catch (e) {
      setError(errText(e, lang))
    } finally {
      setBusy(false)
    }
  }

  function next() {
    if (idx + 1 >= questions.length) {
      props.onFinish({ right: rightCount, total: answers.length, answers })
      return
    }
    setIdx(idx + 1)
    setPicked([])
    setResult(null)
    setError(null)
  }

  function optionClass(key: string): string {
    if (!result) return picked.includes(key) ? 'exam-opt sel' : 'exam-opt'
    if (result.correct_keys.includes(key)) return 'exam-opt right'
    if (picked.includes(key)) return 'exam-opt wrong'
    return 'exam-opt'
  }

  const isLast = idx + 1 >= questions.length
  const sep = lang === 'zh-CN' ? '、' : ', '

  return (
    <div className="exam-view">
      <div className="exam-head">
        <div>
          <h2>{props.title}</h2>
          {props.subtitle ? <div className="exam-head-sub">{props.subtitle}</div> : null}
        </div>
        <button type="button" className="exam-close" onClick={props.onExit}>
          {t('返回', 'Back')}
        </button>
      </div>

      <div className="exam-progress">
        <span>
          {t(`第 ${idx + 1}/${questions.length} 题`, `Question ${idx + 1} / ${questions.length}`)}
        </span>
        <span>
          {variant === 'level' ? (
            <span className="exam-badge">
              {t('已答', 'Answered')} {answers.length}/{questions.length}
            </span>
          ) : (
            <span className="exam-badge gold">
              {t('答对', 'Correct')} {rightCount}/{answers.length || 0}
            </span>
          )}
        </span>
      </div>

      {!question ? (
        <div className="exam-state">{t('暂无题目', 'No questions')}</div>
      ) : (
        <>
          <div className="exam-progress">
            <span className="exam-badge">{typeLabel(question.question_type, lang)}</span>
            {question.question_type === 2 ? (
              <span className="exam-badge">{t('可多选', 'Multiple answers')}</span>
            ) : null}
          </div>

          <p className="exam-title">{question.title}</p>

          <div className="exam-options">
            {question.options.map((opt) => (
              <button
                type="button"
                key={opt.key}
                className={optionClass(opt.key)}
                onClick={() => toggleOption(opt.key)}
                disabled={result !== null}
              >
                <span className="exam-key">{opt.key}</span>
                <span>{opt.text}</span>
              </button>
            ))}
          </div>

          {error ? <div className="exam-tip bad">{error}</div> : null}

          {result ? (
            <div className="exam-feedback">
              <div className={`exam-verdict ${result.is_right ? 'ok' : 'no'}`}>
                {result.is_right
                  ? `✓ ${t('回答正确', 'Correct')}`
                  : `✗ ${t('回答错误', 'Wrong')}`}
              </div>
              <div className="exam-kv">
                {t('正确答案', 'Correct answer')}：
                <b>{result.correct_keys.join(sep) || '—'}</b>
                <br />
                {t('你的作答', 'Your answer')}：<b>{result.user_answer || picked.join(sep) || '—'}</b>
              </div>
              {result.explain ? (
                <div className="exam-explain">
                  {t('史料解析：', 'Explanation: ')}
                  {result.explain}
                </div>
              ) : null}
            </div>
          ) : null}

          <div className="exam-actions">
            {!result ? (
              <button
                type="button"
                className="exam-btn"
                disabled={picked.length === 0 || busy}
                onClick={() => void submit()}
              >
                {busy ? t('提交中…', 'Submitting…') : t('提交答案', 'Submit answer')}
              </button>
            ) : (
              <button type="button" className="exam-btn" onClick={next}>
                {isLast
                  ? variant === 'level'
                    ? t('完成答题，提交关卡', 'Finish and submit level')
                    : t('查看成绩', 'View result')
                  : t('下一题', 'Next question')}
              </button>
            )}
            {!result && picked.length === 0 ? (
              <span className="exam-tip">{t('请先选择答案', 'Please choose an answer first')}</span>
            ) : null}
          </div>
        </>
      )}
    </div>
  )
}
