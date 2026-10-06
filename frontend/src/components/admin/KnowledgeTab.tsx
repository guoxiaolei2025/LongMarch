// A07 LLM 知识库管理：采集任务、待审核变更（unified diff 行级着色审核）、史实校验 Lint
import { useCallback, useState } from 'react'
import { adminApi } from '../../api'
import type { KnowledgeReview, KnowledgeTask, LintIssue, LintReport } from '../../types'
import {
  Confirm,
  Empty,
  FormRow,
  Loading,
  Modal,
  Pager,
  TipBar,
  errText,
  fmtTime,
  tt,
  useList,
  type Lang,
} from './common'

function taskStatusLabel(v: number, lang: Lang): string {
  switch (v) {
    case 0:
      return tt(lang, '待执行', 'Queued')
    case 1:
      return tt(lang, '采集中', 'Crawling')
    case 2:
      return tt(lang, '待人工审核', 'Pending review')
    case 3:
      return tt(lang, '已生效', 'Published')
    case 4:
      return tt(lang, '已驳回', 'Rejected')
    default:
      return `#${v}`
  }
}

function reviewStatusLabel(v: number, lang: Lang): string {
  if (v === 1) return tt(lang, '已通过', 'Approved')
  if (v === 2) return tt(lang, '已驳回', 'Rejected')
  return tt(lang, '待审核', 'Pending')
}

function reviewBadgeClass(v: number): string {
  return v === 1 ? 'ok' : v === 2 ? 'bad' : 'pending'
}

function diffLineClass(line: string): string {
  if (line.startsWith('@@')) return 'hunk'
  if (line.startsWith('+++') || line.startsWith('---') || line.startsWith('diff ') || line.startsWith('index '))
    return 'meta'
  if (line.startsWith('+')) return 'add'
  if (line.startsWith('-')) return 'del'
  return 'ctx'
}

/** 采集任务 */
function TaskSection({ lang, onIngested }: { lang: Lang; onIngested: () => void }) {
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [open, setOpen] = useState(false)
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState('')
  const [sourceUrl, setSourceUrl] = useState('')
  const [sourceName, setSourceName] = useState('')
  const [title, setTitle] = useState('')
  const [text, setText] = useState('')
  const [runIngest, setRunIngest] = useState(true)

  const list = useList<KnowledgeTask>('tasks', (page, pageSize) =>
    adminApi.tasks({ page, page_size: pageSize }),
    10,
  )

  const resetForm = () => {
    setSourceUrl('')
    setSourceName('')
    setTitle('')
    setText('')
    setRunIngest(true)
    setFormError('')
  }

  const submit = async () => {
    if (!sourceUrl.trim()) {
      setFormError(tt(lang, '来源 URL 不能为空', 'Source URL is required'))
      return
    }
    setSaving(true)
    setFormError('')
    try {
      const res = await adminApi.createTask({
        source_url: sourceUrl.trim(),
        source_name: sourceName.trim() || undefined,
        title: title.trim() || undefined,
        text: text.trim() || undefined,
        run_ingest: runIngest,
      })
      setOpen(false)
      resetForm()
      setNotice(
        res.review
          ? tt(
              lang,
              `任务已创建，并生成待审核变更 #${res.review.id}，请在下方「待审核变更」中复核。`,
              `Task created and review #${res.review.id} generated. Please review it in the section below.`,
            )
          : tt(lang, '采集任务已创建', 'Crawl task created'),
      )
      onIngested()
      list.reload(1)
    } catch (e) {
      setFormError(errText(e, lang))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="admin-card-block">
      <h3>{tt(lang, '史料采集任务', 'Source crawl tasks')}</h3>

      {error && <TipBar kind="error" text={error} onClose={() => setError('')} />}
      {notice && <TipBar kind="ok" text={notice} onClose={() => setNotice('')} />}
      {list.error ? (
        <TipBar kind="error" text={errText(list.error, lang)} onClose={() => list.setError(null)} />
      ) : null}

      <div className="admin-toolbar">
        <button className="admin-btn primary" type="button" onClick={() => setOpen(true)}>
          + {tt(lang, '新建采集任务', 'New crawl task')}
        </button>
        <button className="admin-btn ghost" type="button" onClick={() => list.reload()} disabled={list.loading}>
          {tt(lang, '刷新', 'Refresh')}
        </button>
      </div>

      {list.loading ? (
        <Loading lang={lang} />
      ) : list.list.length === 0 ? (
        <Empty lang={lang} text={tt(lang, '暂无采集任务', 'No crawl tasks')} />
      ) : (
        <>
          <div className="admin-table-wrap">
            <table className="admin-table">
              <thead>
                <tr>
                  <th className="nowrap">ID</th>
                  <th>{tt(lang, '来源', 'Source')}</th>
                  <th className="nowrap">{tt(lang, '状态', 'Status')}</th>
                  <th className="nowrap">{tt(lang, '冲突告警', 'Conflict')}</th>
                  <th>{tt(lang, '摄取结果', 'Crawl result')}</th>
                  <th className="nowrap">{tt(lang, '创建时间', 'Created')}</th>
                </tr>
              </thead>
              <tbody>
                {list.list.map((t) => (
                  <tr key={t.id}>
                    <td className="nowrap">{t.id}</td>
                    <td>
                      <span className="admin-cell-strong">{t.source_name || '—'}</span>
                      <a className="admin-cell-sub" href={t.source_url} target="_blank" rel="noreferrer">
                        {t.source_url.length > 56 ? `${t.source_url.slice(0, 56)}…` : t.source_url}
                      </a>
                    </td>
                    <td className="nowrap">
                      <span className="badge mute">{taskStatusLabel(t.task_status, lang)}</span>
                    </td>
                    <td className="nowrap">
                      {t.conflict_alert === 1 ? (
                        <span className="badge bad">{tt(lang, '有史实冲突', 'Conflict')}</span>
                      ) : (
                        <span className="badge ok">{tt(lang, '无冲突', 'Clear')}</span>
                      )}
                    </td>
                    <td>{t.crawl_result ? t.crawl_result.slice(0, 160) : '—'}</td>
                    <td className="nowrap">{fmtTime(t.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pager
            lang={lang}
            page={list.page}
            pageSize={list.pageSize}
            total={list.total}
            onPage={(p) => list.goto(p)}
          />
        </>
      )}

      {open && (
        <Modal
          title={tt(lang, '新建采集任务', 'New crawl task')}
          onClose={() => setOpen(false)}
          footer={
            <>
              <button className="admin-btn ghost" type="button" onClick={() => setOpen(false)} disabled={saving}>
                {tt(lang, '取消', 'Cancel')}
              </button>
              <button className="admin-btn primary" type="button" onClick={() => void submit()} disabled={saving}>
                {saving ? tt(lang, '提交中…', 'Submitting…') : tt(lang, '创建任务', 'Create task')}
              </button>
            </>
          }
        >
          {formError && <TipBar kind="error" text={formError} onClose={() => setFormError('')} />}
          <div className="admin-form">
            <FormRow label={tt(lang, '来源 URL', 'Source URL')}>
              <input
                type="text"
                value={sourceUrl}
                placeholder="https://www.dswxyjy.org.cn/…"
                onChange={(e) => setSourceUrl(e.target.value)}
              />
            </FormRow>
            <FormRow label={tt(lang, '来源名称', 'Source name')}>
              <input
                type="text"
                value={sourceName}
                placeholder={tt(lang, '党史网 / 学习强国 等', 'e.g. Party History Network')}
                onChange={(e) => setSourceName(e.target.value)}
              />
            </FormRow>
            <FormRow label={tt(lang, '素材标题', 'Title')}>
              <input type="text" value={title} onChange={(e) => setTitle(e.target.value)} />
            </FormRow>
            <FormRow label={tt(lang, '粘贴正文', 'Paste text')}>
              <textarea
                value={text}
                placeholder={tt(
                  lang,
                  '选填：可直接粘贴正文文本，留空则由后端抓取来源 URL',
                  'Optional: paste the article body; leave empty to let the backend fetch the URL',
                )}
                onChange={(e) => setText(e.target.value)}
              />
            </FormRow>
            <FormRow label={tt(lang, '立即摄取', 'Run ingest')}>
              <label className="admin-check">
                <input type="checkbox" checked={runIngest} onChange={(e) => setRunIngest(e.target.checked)} />
                {tt(lang, '创建后立即执行 LLM 摄取（生成待审核变更）', 'Run LLM ingest immediately (creates a pending review)')}
              </label>
            </FormRow>
          </div>
        </Modal>
      )}
    </div>
  )
}

/** 待审核变更（含 diff 审核） */
function ReviewSection({ lang, version }: { lang: Lang; version: number }) {
  const [status, setStatus] = useState('0')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [detail, setDetail] = useState<KnowledgeReview | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [note, setNote] = useState('')
  const [actionError, setActionError] = useState('')
  const [busy, setBusy] = useState(false)
  const [pendingReject, setPendingReject] = useState(false)

  const list = useList<KnowledgeReview>(
    `${status}|${version}`,
    (page, pageSize) =>
      adminApi.reviews({
        status: status === 'all' ? undefined : Number(status),
        page,
        page_size: pageSize,
      }),
    10,
  )

  const openDetail = async (row: KnowledgeReview) => {
    setDetailLoading(true)
    setDetail(row)
    setNote(row.review_note || '')
    setActionError('')
    try {
      const full = await adminApi.review(row.id)
      setDetail(full)
    } catch (e) {
      setActionError(errText(e, lang))
    } finally {
      setDetailLoading(false)
    }
  }

  const approve = async () => {
    if (!detail) return
    setBusy(true)
    setActionError('')
    try {
      await adminApi.approveReview(detail.id, note.trim() || undefined)
      setNotice(tt(lang, '变更已通过并合入知识库', 'Change approved and merged into the knowledge base'))
      setDetail(null)
      list.reload()
    } catch (e) {
      setActionError(errText(e, lang))
    } finally {
      setBusy(false)
    }
  }

  const reject = async () => {
    if (!detail) return
    if (!note.trim()) {
      setActionError(tt(lang, '驳回必须填写理由', 'A reason is required when rejecting'))
      return
    }
    setBusy(true)
    setActionError('')
    try {
      await adminApi.rejectReview(detail.id, note.trim())
      setNotice(tt(lang, '变更已驳回', 'Change rejected'))
      setDetail(null)
      setPendingReject(false)
      list.reload()
    } catch (e) {
      setActionError(errText(e, lang))
    } finally {
      setBusy(false)
    }
  }

  const diffLines = (detail?.diff_text || '').split('\n')

  return (
    <div className="admin-card-block">
      <h3>{tt(lang, '待审核变更', 'Pending knowledge changes')}</h3>

      {error && <TipBar kind="error" text={error} onClose={() => setError('')} />}
      {notice && <TipBar kind="ok" text={notice} onClose={() => setNotice('')} />}
      {list.error ? (
        <TipBar kind="error" text={errText(list.error, lang)} onClose={() => list.setError(null)} />
      ) : null}

      <div className="admin-toolbar">
        <select className="admin-select" style={{ width: 200 }} value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="0">{tt(lang, '待审核', 'Pending')}</option>
          <option value="1">{tt(lang, '已通过', 'Approved')}</option>
          <option value="2">{tt(lang, '已驳回', 'Rejected')}</option>
          <option value="all">{tt(lang, '全部状态', 'All states')}</option>
        </select>
        <button className="admin-btn ghost" type="button" onClick={() => list.reload()} disabled={list.loading}>
          {tt(lang, '刷新', 'Refresh')}
        </button>
      </div>

      {list.loading ? (
        <Loading lang={lang} />
      ) : list.list.length === 0 ? (
        <Empty lang={lang} text={tt(lang, '暂无待审核变更', 'No pending changes')} />
      ) : (
        <>
          <div className="admin-table-wrap">
            <table className="admin-table">
              <thead>
                <tr>
                  <th className="nowrap">ID</th>
                  <th className="nowrap">{tt(lang, '状态', 'Status')}</th>
                  <th>{tt(lang, '来源 / 标题', 'Source / Title')}</th>
                  <th className="nowrap">{tt(lang, '页面数', 'Pages')}</th>
                  <th className="nowrap">{tt(lang, '创建时间', 'Created')}</th>
                  <th className="nowrap">{tt(lang, '操作', 'Actions')}</th>
                </tr>
              </thead>
              <tbody>
                {list.list.map((r) => (
                  <tr key={r.id}>
                    <td className="nowrap">{r.id}</td>
                    <td className="nowrap">
                      <span className={`badge ${reviewBadgeClass(r.status)}`}>{reviewStatusLabel(r.status, lang)}</span>
                    </td>
                    <td>
                      <span className="admin-cell-strong">{r.title || '—'}</span>
                      <span className="admin-cell-sub">{r.source_name || '—'}</span>
                      {r.source_url && (
                        <a className="admin-cell-sub" href={r.source_url} target="_blank" rel="noreferrer">
                          {r.source_url.length > 56 ? `${r.source_url.slice(0, 56)}…` : r.source_url}
                        </a>
                      )}
                    </td>
                    <td className="nowrap">{r.page_count}</td>
                    <td className="nowrap">{fmtTime(r.created_at)}</td>
                    <td className="nowrap">
                      <button className="admin-btn sm" type="button" onClick={() => void openDetail(r)}>
                        {tt(lang, '查看 diff / 审核', 'View diff / review')}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pager
            lang={lang}
            page={list.page}
            pageSize={list.pageSize}
            total={list.total}
            onPage={(p) => list.goto(p)}
          />
        </>
      )}

      {detail && (
        <Modal
          title={`${tt(lang, '变更审核', 'Review change')} #${detail.id}`}
          onClose={() => setDetail(null)}
          size="wide"
          footer={
            <>
              <button className="admin-btn ghost" type="button" onClick={() => setDetail(null)} disabled={busy}>
                {tt(lang, '关闭', 'Close')}
              </button>
              <button
                className="admin-btn danger"
                type="button"
                onClick={() => setPendingReject(true)}
                disabled={busy || detail.status !== 0}
              >
                {tt(lang, '驳回', 'Reject')}
              </button>
              <button
                className="admin-btn primary"
                type="button"
                onClick={() => void approve()}
                disabled={busy || detail.status !== 0}
              >
                {busy ? tt(lang, '处理中…', 'Working…') : tt(lang, '通过并合入', 'Approve & merge')}
              </button>
            </>
          }
        >
          {actionError && <TipBar kind="error" text={actionError} onClose={() => setActionError('')} />}

          <div className="admin-kv" style={{ marginBottom: 12 }}>
            <div>
              <span>{tt(lang, '状态', 'Status')}</span>
              <span className={`badge ${reviewBadgeClass(detail.status)}`}>{reviewStatusLabel(detail.status, lang)}</span>
            </div>
            <div>
              <span>{tt(lang, '标题', 'Title')}</span>
              {detail.title || '—'}
            </div>
            <div>
              <span>{tt(lang, '来源', 'Source')}</span>
              {detail.source_name || '—'}
            </div>
            <div>
              <span>{tt(lang, '页面数', 'Pages')}</span>
              {detail.page_count}
            </div>
            <div>
              <span>{tt(lang, '创建时间', 'Created')}</span>
              {fmtTime(detail.created_at)}
            </div>
            <div>
              <span>{tt(lang, '审核人', 'Reviewer')}</span>
              {detail.reviewer || '—'}
            </div>
            <div>
              <span>{tt(lang, '审核时间', 'Reviewed at')}</span>
              {fmtTime(detail.reviewed_at)}
            </div>
            <div>
              <span>{tt(lang, '待审快照', 'Pending dir')}</span>
              {detail.pending_dir || '—'}
            </div>
          </div>

          {detail.summary && (
            <div className="llm-box" style={{ marginBottom: 12 }}>
              {detail.summary}
            </div>
          )}

          <span className="admin-field-label">{tt(lang, '变更内容（unified diff）', 'Change (unified diff)')}</span>
          {detailLoading ? (
            <Loading lang={lang} text={tt(lang, '正在读取 diff…', 'Loading diff…')} />
          ) : detail.diff_text ? (
            <pre className="diff-view">
              {diffLines.map((line, i) => (
                <span key={i} className={`diff-line ${diffLineClass(line)}`}>
                  {line === '' ? ' ' : line}
                </span>
              ))}
            </pre>
          ) : (
            <Empty lang={lang} text={tt(lang, '该变更没有 diff 文本', 'No diff text for this change')} />
          )}

          <div className="admin-form" style={{ marginTop: 12 }}>
            <FormRow label={tt(lang, '审核备注', 'Review note')}>
              <textarea
                value={note}
                placeholder={tt(lang, '通过时可选；驳回时必填理由', 'Optional when approving; required when rejecting')}
                onChange={(e) => setNote(e.target.value)}
                disabled={detail.status !== 0}
              />
            </FormRow>
          </div>
        </Modal>
      )}

      {pendingReject && detail && (
        <Confirm
          lang={lang}
          busy={busy}
          text={tt(
            lang,
            `确认驳回变更 #${detail.id}？驳回后该次快照将被丢弃。`,
            `Reject change #${detail.id}? The pending snapshot will be discarded.`,
          )}
          onOk={() => void reject()}
          onCancel={() => setPendingReject(false)}
        />
      )}
    </div>
  )
}

/** 史实校验 Lint */
function LintSection({ lang }: { lang: Lang }) {
  const [report, setReport] = useState<LintReport | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const run = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      setReport(await adminApi.lint())
    } catch (e) {
      setError(errText(e, lang))
    } finally {
      setLoading(false)
    }
  }, [lang])

  const groups: { level: LintIssue['level']; zh: string; en: string }[] = [
    { level: 'error', zh: '错误', en: 'Errors' },
    { level: 'warning', zh: '警告', en: 'Warnings' },
    { level: 'info', zh: '提示', en: 'Info' },
  ]

  return (
    <div className="admin-card-block">
      <h3>{tt(lang, '知识库史实校验（Lint）', 'Knowledge base lint')}</h3>
      <p className="admin-hint">
        {tt(
          lang,
          '对知识库页面执行一致性 / 史实冲突校验，可能耗时较久（含 LLM 分析），请耐心等待。',
          'Runs consistency and historical-fact checks (including LLM analysis). This may take a while.',
        )}
      </p>

      {error && <TipBar kind="error" text={error} onClose={() => setError('')} />}

      <div className="admin-toolbar">
        <button className="admin-btn primary" type="button" onClick={() => void run()} disabled={loading}>
          {loading ? tt(lang, '校验中…', 'Checking…') : tt(lang, '运行史实校验', 'Run lint')}
        </button>
      </div>

      {loading && <Loading lang={lang} text={tt(lang, '正在校验知识库，请稍候…', 'Validating the knowledge base…')} />}

      {!loading && report && (
        <>
          <div className="admin-kv" style={{ marginBottom: 12 }}>
            <div>
              <span>{tt(lang, '校验时间', 'Checked at')}</span>
              {fmtTime(report.checked_at)}
            </div>
            <div>
              <span>{tt(lang, '页面数', 'Pages')}</span>
              {report.page_count}
            </div>
            <div>
              <span>{tt(lang, '问题统计', 'Issues')}</span>
              <span className="badge bad">error {report.summary.error}</span>{' '}
              <span className="badge pending">warning {report.summary.warning}</span>{' '}
              <span className="badge mute">info {report.summary.info}</span>
            </div>
          </div>

          {report.llm_analysis && (
            <>
              <span className="admin-field-label">{tt(lang, 'LLM 分析结论', 'LLM analysis')}</span>
              <div className="llm-box" style={{ marginBottom: 14 }}>
                {report.llm_analysis}
              </div>
            </>
          )}

          {report.issues.length === 0 ? (
            <Empty lang={lang} text={tt(lang, '未发现史实问题', 'No issues found')} />
          ) : (
            groups.map((g) => {
              const items = report.issues.filter((i) => i.level === g.level)
              if (items.length === 0) return null
              return (
                <div className={`lint-group ${g.level}`} key={g.level}>
                  <h4>
                    {tt(lang, g.zh, g.en)}（{items.length}）
                  </h4>
                  <div className="admin-table-wrap">
                    <table className="admin-table">
                      <thead>
                        <tr>
                          <th className="nowrap">{tt(lang, '类型', 'Kind')}</th>
                          <th className="nowrap">{tt(lang, '页面', 'Page')}</th>
                          <th>{tt(lang, '详情', 'Detail')}</th>
                          <th>{tt(lang, '修复建议', 'Suggestion')}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {items.map((it, idx) => (
                          <tr key={`${g.level}-${idx}`}>
                            <td className="nowrap">{it.kind}</td>
                            <td className="nowrap">{it.page}</td>
                            <td>{it.detail}</td>
                            <td>{it.suggestion || '—'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )
            })
          )}
        </>
      )}

      {!loading && !report && (
        <Empty lang={lang} text={tt(lang, '尚未运行校验，点击上方按钮开始', 'Lint has not been run yet')} />
      )}
    </div>
  )
}

export default function KnowledgeTab({ lang }: { lang: Lang }) {
  const [version, setVersion] = useState(0)

  return (
    <div>
      <h3 className="admin-page-title">{tt(lang, 'LLM 知识库管理', 'LLM knowledge base')}</h3>
      <p className="admin-page-desc">
        {tt(
          lang,
          '配置权威史料采集任务、复核待审核变更（unified diff 行级对比）、执行史实校验。',
          'Configure source crawl tasks, review pending changes (line-level unified diff) and run historical-fact lint.',
        )}
      </p>

      <TaskSection lang={lang} onIngested={() => setVersion((v) => v + 1)} />
      <ReviewSection lang={lang} version={version} />
      <LintSection lang={lang} />
    </div>
  )
}
