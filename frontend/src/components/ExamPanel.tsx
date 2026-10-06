// 答题研学模块（U06 首页 / U07 自由练习 / U08 闯关研学与证书 / U09 错题本 / 学习统计）
// 契约来源：src/api.ts、src/types.ts；样式见 src/exam.css。

import { useEffect, useState } from 'react'
import type { JSX } from 'react'
import { currentUserId, fetchExamStats, fetchQuestions, getStoredUser, submitAnswer } from '../api'
import type { AuthUser, Certificate, ExamStats, QuizQuestion, SubmitResult } from '../types'
import CertificateView from './CertificateView'
import LevelView from './exam/LevelView'
import QuizRunner, { type QuizSummary } from './exam/QuizRunner'
import StatsView from './exam/StatsView'
import WrongBookView from './exam/WrongBookView'
import { errText, makeT, pct, shuffle, StateBlock, useAsyncData, type Lang, type Translate } from './exam/shared'
import { roleLabel } from '../labels'
import '../exam.css'

type View = 'home' | 'practice' | 'levels' | 'wrong' | 'stats'

export default function ExamPanel(props: {
  lang: 'zh-CN' | 'en-US'
  onClose: () => void
  user?: AuthUser | null
  onOpenAuth?: () => void
}): JSX.Element {
  const { lang, onOpenAuth } = props
  const activeUser: AuthUser | null = props.user ?? getStoredUser()

  const [view, setView] = useState<View>('home')
  const [certificate, setCertificate] = useState<Certificate | null>(null)

  return (
    <>
      <div className="exam-shell">
        {view === 'home' ? (
          <HomeView lang={lang} user={activeUser} onPick={setView} onClose={props.onClose} />
        ) : null}
        {view === 'practice' ? (
          <PracticeView lang={lang} onHome={() => setView('home')} />
        ) : null}
        {view === 'levels' ? (
          <LevelView
            lang={lang}
            user={activeUser}
            onOpenAuth={onOpenAuth}
            onShowCertificate={setCertificate}
            onBack={() => setView('home')}
          />
        ) : null}
        {view === 'wrong' ? <WrongBookView lang={lang} onBack={() => setView('home')} /> : null}
        {view === 'stats' ? <StatsView lang={lang} onBack={() => setView('home')} /> : null}
      </div>

      {certificate ? (
        <CertificateView certificate={certificate} lang={lang} onClose={() => setCertificate(null)} />
      ) : null}
    </>
  )
}

// ============================================================
// 首页（U06）：个人学习数据摘要 + 四个模式入口
// ============================================================
function HomeView(props: {
  lang: Lang
  user: AuthUser | null
  onPick: (view: View) => void
  onClose: () => void
}): JSX.Element {
  const { lang, user } = props
  const t = makeT(lang)
  const statsReq = useAsyncData(() => fetchExamStats(lang), [lang])
  const stats: ExamStats | null = statsReq.data
  const uid = currentUserId()

  const modes: { key: View; icon: string; title: string; desc: string }[] = [
    {
      key: 'practice',
      icon: '📘',
      title: t('自由练习', 'Free practice'),
      desc: t('随机抽题、逐题作答，提交后立刻查看答案与史料解析', 'Random questions with instant answers and sources'),
    },
    {
      key: 'levels',
      icon: '🚩',
      title: t('闯关研学', 'Level challenge'),
      desc: t('沿长征时间线逐关挑战，通关可领取中英双语电子证书', 'Clear levels along the Long March timeline and earn a certificate'),
    },
    {
      key: 'wrong',
      icon: '📝',
      title: t('错题本', 'Wrong-answer book'),
      desc: t('回顾历史错题与解析，重练答对即可移出错题本', 'Review wrong questions and clear them by answering correctly'),
    },
    {
      key: 'stats',
      icon: '📊',
      title: t('学习统计', 'Study statistics'),
      desc: t('查看总答题数、正确率、分题型数据与最近作答记录', 'See totals, accuracy, per-type data and recent records'),
    },
  ]

  return (
    <div className="exam-view">
      <div className="exam-head">
        <div>
          <h2>{t('答题研学', 'Quiz & Study')}</h2>
          <div className="exam-head-sub">
            {t('以长征历史知识题库巩固研学成果', 'Reinforce your study with Long March history questions')}
          </div>
        </div>
        <button type="button" className="exam-close" onClick={props.onClose}>
          {t('关闭', 'Close')}
        </button>
      </div>

      <div className="exam-identity">
        {user ? (
          <>
            <span>
              {t('登录用户', 'Signed in as')}：<b>{user.nickname || user.username}</b>
            </span>
            <span className="exam-badge">{roleLabel(user.role, lang)}</span>
          </>
        ) : (
          <>
            <span>
              {t('当前为游客身份', 'Guest mode')}：<b>{uid}</b>
            </span>
            <span className="exam-badge">{t('数据保存在本机标识下', 'Data is bound to this device id')}</span>
          </>
        )}
      </div>

      {statsReq.loading ? (
        <StateBlock kind="loading" lang={lang} />
      ) : statsReq.error ? (
        <StateBlock kind="error" lang={lang} text={statsReq.error} onRetry={statsReq.reload} />
      ) : (
        <div className="exam-summary">
          <div className="exam-summary-cell">
            <b>{stats?.answered ?? 0}</b>
            <span>{t('总答题数', 'Answered')}</span>
          </div>
          <div className="exam-summary-cell">
            <b>{stats?.right ?? 0}</b>
            <span>{t('得分（答对）', 'Score (correct)')}</span>
          </div>
          <div className="exam-summary-cell">
            <b>{pct(stats?.accuracy ?? 0)}</b>
            <span>{t('正确率', 'Accuracy')}</span>
          </div>
          <div className="exam-summary-cell">
            <b>{stats?.wrong_count ?? 0}</b>
            <span>{t('错题数', 'Wrong questions')}</span>
          </div>
        </div>
      )}

      <div className="exam-modes">
        {modes.map((m) => (
          <button type="button" key={m.key} className="exam-mode-card" onClick={() => props.onPick(m.key)}>
            <span className="exam-mode-icon">{m.icon}</span>
            <span className="exam-mode-title">{m.title}</span>
            <span className="exam-mode-desc">{m.desc}</span>
          </button>
        ))}
      </div>
    </div>
  )
}

// ============================================================
// 自由练习（U07）：题目乱序、逐题作答、即时反馈、总成绩页
// ============================================================
function practiceComment(rate: number, t: Translate): string {
  if (rate >= 100) return t('满分！长征史实了然于心', 'Perfect! You know the Long March history by heart')
  if (rate >= 80) return t('表现出色，继续保持', 'Great work, keep it up')
  if (rate >= 60) return t('基础不错，再巩固一下会更好', 'Good basics — a little revision helps')
  return t('别灰心，去错题本再练一遍吧', "Don't worry — practise again in the wrong-answer book")
}

function PracticeView(props: { lang: Lang; onHome: () => void }): JSX.Element {
  const { lang } = props
  const t = makeT(lang)

  const [round, setRound] = useState(0)
  const [questions, setQuestions] = useState<QuizQuestion[] | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [summary, setSummary] = useState<QuizSummary | null>(null)

  useEffect(() => {
    let alive = true
    setLoading(true)
    setError(null)
    setSummary(null)
    setQuestions(null)
    // 题目顺序随机打乱，避免刷新/记忆作弊（PRD 防刷新作弊）
    fetchQuestions(lang)
      .then((list) => {
        if (!alive) return
        setQuestions(shuffle(list))
        setLoading(false)
      })
      .catch((e: unknown) => {
        if (!alive) return
        setError(errText(e, lang))
        setLoading(false)
      })
    return () => {
      alive = false
    }
  }, [lang, round])

  const showQuiz = !loading && !error && !summary && questions !== null && questions.length > 0

  if (showQuiz && questions) {
    return (
      <QuizRunner
        lang={lang}
        title={t('自由练习', 'Free practice')}
        subtitle={t('题目随机排列，提交后立即显示答案与解析', 'Questions are shuffled; answers and sources appear right after submitting')}
        questions={questions}
        variant="practice"
        onSubmit={(q: QuizQuestion, answer: string): Promise<SubmitResult> =>
          submitAnswer(q.id, answer, { lang, mode: 'practice' })
        }
        onFinish={setSummary}
        onExit={props.onHome}
      />
    )
  }

  const rate = summary && summary.total > 0 ? (summary.right / summary.total) * 100 : 0

  return (
    <div className="exam-view">
      <div className="exam-head">
        <div>
          <h2>{summary ? t('练习成绩', 'Practice result') : t('自由练习', 'Free practice')}</h2>
          <div className="exam-head-sub">
            {t('逐题作答，提交后查看正确答案与史料解析', 'Answer question by question and check the sources')}
          </div>
        </div>
        <button type="button" className="exam-close" onClick={props.onHome}>
          {t('返回', 'Back')}
        </button>
      </div>

      {loading ? (
        <StateBlock kind="loading" lang={lang} text={t('正在加载题目…', 'Loading questions…')} />
      ) : error ? (
        <StateBlock kind="error" lang={lang} text={error} onRetry={() => setRound((r) => r + 1)} />
      ) : summary ? (
        <>
          <div className="exam-score">
            <b>
              {summary.right}/{summary.total}
            </b>
            <span>{t('答对题数 / 总题数', 'Correct / total')}</span>
          </div>
          <div className="exam-comment">
            {t('正确率', 'Accuracy')}：{pct(rate)}
          </div>
          <div className="exam-comment">{practiceComment(rate, t)}</div>
          <div className="exam-actions center">
            <button type="button" className="exam-btn" onClick={() => setRound((r) => r + 1)}>
              {t('重新开始', 'Restart')}
            </button>
            <button type="button" className="exam-btn ghost" onClick={props.onHome}>
              {t('返回首页', 'Back to home')}
            </button>
          </div>
        </>
      ) : (
        <StateBlock
          kind="empty"
          lang={lang}
          text={t('题库暂无题目，请稍后再来', 'No questions available yet')}
        />
      )}
    </div>
  )
}
