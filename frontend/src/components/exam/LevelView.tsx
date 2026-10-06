// 闯关研学（U07/U08）：关卡时间线 → 一次性答完整关 → 服务端判分 → 领取/查看证书

import { useMemo, useState } from 'react'
import type { JSX } from 'react'
import { fetchLevels, fetchMyCertificates, fetchQuestions, issueCertificate, submitAnswer, submitLevel } from '../../api'
import type { AuthUser, Certificate, ExamLevel, LevelSubmitResult, QuizQuestion, SubmitResult } from '../../types'
import QuizRunner, { type QuizSummary } from './QuizRunner'
import { errText, fmtDate, makeT, pct, StateBlock, useAsyncData, type Lang } from './shared'

type Stage = 'list' | 'run' | 'result'

export default function LevelView(props: {
  lang: Lang
  user?: AuthUser | null
  onOpenAuth?: () => void
  onShowCertificate: (cert: Certificate) => void
  onBack: () => void
}): JSX.Element {
  const { lang } = props
  const t = makeT(lang)

  const levelsReq = useAsyncData(() => fetchLevels(lang), [lang])
  const certsReq = useAsyncData(() => fetchMyCertificates(lang), [lang])

  const levels = useMemo(
    () => (levelsReq.data ?? []).slice().sort((a, b) => a.sort - b.sort),
    [levelsReq.data],
  )
  const certs = certsReq.data ?? []

  const [stage, setStage] = useState<Stage>('list')
  const [active, setActive] = useState<ExamLevel | null>(null)
  const [questions, setQuestions] = useState<QuizQuestion[] | null>(null)
  const [runLoading, setRunLoading] = useState(false)
  const [runError, setRunError] = useState<string | null>(null)
  const [result, setResult] = useState<LevelSubmitResult | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)
  const [certName, setCertName] = useState('')
  const [claiming, setClaiming] = useState(false)

  const allCleared = levels.length > 0 && levels.every((lv) => lv.status === 2)

  async function startLevel(level: ExamLevel) {
    setActive(level)
    setResult(null)
    setMsg(null)
    setQuestions(null)
    setRunError(null)
    setRunLoading(true)
    setStage('run')
    try {
      const list = await fetchQuestions(lang, { level_key: level.key })
      setQuestions(list)
    } catch (e) {
      setRunError(errText(e, lang))
    } finally {
      setRunLoading(false)
    }
  }

  function onLevelClick(level: ExamLevel) {
    const locked = level.status === 0 && !level.unlocked
    if (locked) {
      setMsg(t('需先通关上一关', 'Clear the previous level first'))
      return
    }
    if (level.question_count === 0) {
      setMsg(t('该关卡暂无题目，请稍后再来', 'No questions in this level yet'))
      return
    }
    void startLevel(level)
  }

  async function finishRun(summary: QuizSummary) {
    if (!active) return
    setSubmitting(true)
    setMsg(null)
    try {
      const res = await submitLevel(active.key, summary.answers, {
        lang,
        user_name: props.user?.nickname || props.user?.username || undefined,
      })
      setResult(res)
      setStage('result')
      levelsReq.reload()
      certsReq.reload()
      if (res.certificate) props.onShowCertificate(res.certificate)
    } catch (e) {
      setMsg(errText(e, lang))
    } finally {
      setSubmitting(false)
    }
  }

  async function claimCertificate() {
    if (!props.user) {
      props.onOpenAuth?.()
      setMsg(t('登录后可下载署名证书', 'Log in to download a signed certificate'))
      return
    }
    const signer = (certName || props.user.nickname || props.user.username || '').trim()
    if (!signer) {
      setMsg(t('请输入证书署名', 'Please enter the name on the certificate'))
      return
    }
    setClaiming(true)
    setMsg(null)
    try {
      const cert = await issueCertificate(signer, { lang })
      certsReq.reload()
      props.onShowCertificate(cert)
    } catch (e) {
      setMsg(errText(e, lang))
    } finally {
      setClaiming(false)
    }
  }

  // ---------------- 答题中 ----------------
  if (stage === 'run') {
    if (runLoading || runError || !questions || questions.length === 0) {
      return (
        <div className="exam-view">
          <div className="exam-head">
            <div>
              <h2>
                {lang === 'zh-CN' ? active?.title_zh || '' : active?.title_en || active?.title_zh || ''}
              </h2>
              <div className="exam-head-sub">{t('关卡答题', 'Level quiz')}</div>
            </div>
            <button type="button" className="exam-close" onClick={() => setStage('list')}>
              {t('返回', 'Back')}
            </button>
          </div>
          {runLoading ? (
            <StateBlock kind="loading" lang={lang} text={t('正在加载关卡题目…', 'Loading level questions…')} />
          ) : runError ? (
            <StateBlock
              kind="error"
              lang={lang}
              text={runError}
              onRetry={() => (active ? void startLevel(active) : setStage('list'))}
            />
          ) : (
            <StateBlock kind="empty" lang={lang} text={t('该关卡暂无题目', 'No questions in this level')} />
          )}
        </div>
      )
    }
    return (
      <div className="exam-view">
        {msg ? <div className="exam-tip bad">{msg}</div> : null}
        <QuizRunner
          lang={lang}
          title={lang === 'zh-CN' ? active?.title_zh || '' : active?.title_en || active?.title_zh || ''}
          subtitle={t('逐题作答，全部完成后由系统判分', 'Answer every question, then the score is graded by the server')}
          questions={questions}
          variant="level"
          onSubmit={(q: QuizQuestion, answer: string): Promise<SubmitResult> =>
            submitAnswer(q.id, answer, { lang, mode: 'level' })
          }
          onFinish={(summary) => void finishRun(summary)}
          onExit={() => {
            setStage('list')
            setMsg(null)
          }}
        />
      </div>
    )
  }

  // ---------------- 关卡结果 ----------------
  if (stage === 'result' && result) {
    const scorePct = result.total > 0 ? (result.right / result.total) * 100 : 0
    return (
      <div className="exam-view">
        <div className="exam-head">
          <div>
            <h2>
              {lang === 'zh-CN' ? active?.title_zh || '' : active?.title_en || active?.title_zh || ''}
            </h2>
            <div className="exam-head-sub">{t('关卡结果', 'Level result')}</div>
          </div>
          <button type="button" className="exam-close" onClick={() => setStage('list')}>
            {t('返回', 'Back')}
          </button>
        </div>

        <div className="exam-score">
          <b>{result.score}</b>
          <span>
            {t('本次得分（通过线 ', 'Score (pass line ')}
            {result.pass_score}
            {t('）', ')')}
          </span>
        </div>
        <div className="exam-comment">
          {result.passed
            ? t('恭喜通过本关，长征精神薪火相传！', 'Level passed. The Long March spirit lives on!')
            : t('暂未通过，回到错题本再练一练吧', 'Not passed yet — practise again in the wrong-answer book')}
        </div>

        <div className="exam-result-box">
          <div className="exam-result-row">
            <span>{t('答对题数', 'Correct answers')}</span>
            <b>
              {result.right}/{result.total}
            </b>
          </div>
          <div className="exam-result-row">
            <span>{t('正确率', 'Accuracy')}</span>
            <b>{pct(scorePct)}</b>
          </div>
          <div className="exam-result-row">
            <span>{t('通过状态', 'Status')}</span>
            <b className={result.passed ? 'exam-line good' : 'exam-line bad'}>
              {result.passed ? t('已通过', 'Passed') : t('未通过', 'Not passed')}
            </b>
          </div>
          {result.passed && (result.unlocked_next || result.next_level_key) ? (
            <div className="exam-result-row">
              <span>{t('解锁下一关', 'Next level unlocked')}</span>
              <b>{result.unlocked_next || result.next_level_key}</b>
            </div>
          ) : null}
        </div>

        {result.all_passed || allCleared ? (
          <ClaimBox
            lang={lang}
            user={props.user ?? null}
            certName={certName}
            onCertName={setCertName}
            claiming={claiming}
            onClaim={() => void claimCertificate()}
            msg={msg}
          />
        ) : msg ? (
          <div className="exam-tip warn">{msg}</div>
        ) : null}

        <div className="exam-actions">
          <button type="button" className="exam-btn ghost" onClick={() => setStage('list')}>
            {t('返回关卡列表', 'Back to levels')}
          </button>
          {active ? (
            <button
              type="button"
              className="exam-btn ghost"
              onClick={() => void startLevel(active)}
            >
              {t('再挑战一次', 'Try again')}
            </button>
          ) : null}
        </div>
      </div>
    )
  }

  // ---------------- 关卡列表 ----------------
  return (
    <div className="exam-view">
      <div className="exam-head">
        <div>
          <h2>{t('闯关研学', 'Level Challenge')}</h2>
          <div className="exam-head-sub">
            {t('按长征时间线逐关挑战，通关可领取研学证书', 'Clear levels along the Long March timeline to earn a certificate')}
          </div>
        </div>
        <button type="button" className="exam-close" onClick={props.onBack}>
          {t('返回', 'Back')}
        </button>
      </div>

      {msg ? <div className="exam-tip warn">{msg}</div> : null}

      {levelsReq.loading ? (
        <StateBlock kind="loading" lang={lang} />
      ) : levelsReq.error ? (
        <StateBlock kind="error" lang={lang} text={levelsReq.error} onRetry={levelsReq.reload} />
      ) : levels.length === 0 ? (
        <StateBlock kind="empty" lang={lang} text={t('暂无闯关关卡', 'No levels available')} />
      ) : (
        <div className="exam-levels">
          {levels.map((level, i) => {
            const locked = level.status === 0 && !level.unlocked
            const cls = level.status === 2 ? 'passed' : locked ? 'locked' : 'open'
            return (
              <button
                type="button"
                key={level.key}
                className={`exam-level ${cls}`}
                onClick={() => onLevelClick(level)}
              >
                <span className="exam-level-dot">{locked ? '🔒' : level.status === 2 ? '✓' : i + 1}</span>
                <span className="exam-level-body">
                  <span className="exam-level-title">
                    {lang === 'zh-CN' ? level.title_zh : level.title_en || level.title_zh}
                  </span>
                  <span className="exam-level-meta">
                    {t('题目数', 'Questions')}：{level.question_count}
                    {level.status === 2 ? (
                      <>
                        <br />
                        {t('最好成绩', 'Best score')}：{level.best_score}/{level.total || level.question_count}
                      </>
                    ) : null}
                    {locked ? (
                      <>
                        <br />
                        {t('未解锁，需先通关上一关', 'Locked — clear the previous level first')}
                      </>
                    ) : null}
                  </span>
                </span>
                <span className={`exam-badge ${level.status === 2 ? 'ok' : locked ? '' : 'gold'}`}>
                  {level.status === 2
                    ? t('已通关', 'Cleared')
                    : locked
                      ? t('未解锁', 'Locked')
                      : t('已解锁', 'Unlocked')}
                </span>
              </button>
            )
          })}
        </div>
      )}

      {allCleared ? (
        <ClaimBox
          lang={lang}
          user={props.user ?? null}
          certName={certName}
          onCertName={setCertName}
          claiming={claiming}
          onClaim={() => void claimCertificate()}
          msg={msg}
        />
      ) : null}

      <div className="exam-section-title">{t('我的证书', 'My certificates')}</div>
      {certsReq.loading ? (
        <StateBlock kind="loading" lang={lang} />
      ) : certsReq.error ? (
        <StateBlock kind="error" lang={lang} text={certsReq.error} onRetry={certsReq.reload} />
      ) : certs.length === 0 ? (
        <StateBlock kind="empty" lang={lang} text={t('暂无证书，通关后可领取', 'No certificate yet — clear all levels to claim one')} />
      ) : (
        <div className="exam-list">
          {certs.map((cert) => (
            <button
              type="button"
              key={cert.id}
              className="exam-level open"
              onClick={() => props.onShowCertificate(cert)}
            >
              <span className="exam-level-dot">🎖</span>
              <span className="exam-level-body">
                <span className="exam-level-title">{cert.cert_no}</span>
                <span className="exam-level-meta">
                  {t('署名', 'Name')}：{cert.user_name || t('未署名', 'Unsigned')} ·{' '}
                  {t('签发', 'Issued')}：{fmtDate(cert.issued_at)} · {cert.total_score}
                  {t(' 分', ' pts')}
                </span>
              </span>
              <span className="exam-badge gold">{t('查看/下载', 'View / Download')}</span>
            </button>
          ))}
        </div>
      )}

      {submitting ? <div className="exam-tip warn">{t('正在提交关卡成绩…', 'Submitting level score…')}</div> : null}
    </div>
  )
}

function ClaimBox(props: {
  lang: Lang
  user: AuthUser | null
  certName: string
  onCertName: (v: string) => void
  claiming: boolean
  onClaim: () => void
  msg: string | null
}): JSX.Element {
  const t = makeT(props.lang)
  return (
    <div className="exam-result-box">
      <div className="exam-section-title" style={{ marginTop: 0 }}>
        {t('领取研学证书', 'Claim study certificate')}
      </div>
      <p className="exam-tip">
        {props.user
          ? t('请输入证书署名（默认使用账号昵称）', 'Enter the name for the certificate (account nickname by default)')
          : t('登录后可下载署名证书', 'Log in to download a signed certificate')}
      </p>
      {props.user ? (
        <input
          className="exam-input"
          value={props.certName}
          placeholder={props.user.nickname || props.user.username}
          onChange={(e) => props.onCertName(e.target.value)}
        />
      ) : null}
      <div className="exam-actions">
        <button type="button" className="exam-btn gold" disabled={props.claiming} onClick={props.onClaim}>
          {props.claiming
            ? t('正在生成证书…', 'Generating…')
            : props.user
              ? t('生成并查看证书', 'Generate certificate')
              : t('登录并领取证书', 'Log in to claim')}
        </button>
      </div>
      {props.msg ? <div className="exam-tip warn">{props.msg}</div> : null}
    </div>
  )
}
