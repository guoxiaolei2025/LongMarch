// A05 题库管理：列表筛选 / 编辑（中英双语题干与选项）/ 审核 / LLM 辅助出题初稿
import { useState } from 'react'
import { adminApi } from '../../api'
import type { AdminQuestion, GenerateQuestionResult } from '../../types'
import {
  AuditBadge,
  Collapse,
  Confirm,
  Empty,
  FormRow,
  Loading,
  Modal,
  Pager,
  TipBar,
  difficultyLabel,
  errText,
  questionTypeLabel,
  tt,
  useList,
  type Lang,
} from './common'

interface OptionRow {
  key: string
  text: string
  is_correct: number
}

interface QuestionForm {
  id: number | null
  question_type: number
  battle_id: string
  person_id: string
  difficulty: number
  title_zh: string
  title_en: string
  explain_zh: string
  explain_en: string
  options_zh: OptionRow[]
  options_en: OptionRow[]
}

type Draft = GenerateQuestionResult['items'][number]

const LETTERS = ['A', 'B', 'C', 'D', 'E', 'F']

function defaultOptions(): OptionRow[] {
  return LETTERS.slice(0, 4).map((k) => ({ key: k, text: '', is_correct: 0 }))
}

function emptyQuestion(): QuestionForm {
  return {
    id: null,
    question_type: 1,
    battle_id: '',
    person_id: '',
    difficulty: 1,
    title_zh: '',
    title_en: '',
    explain_zh: '',
    explain_en: '',
    options_zh: defaultOptions(),
    options_en: defaultOptions(),
  }
}

function toRows(options: { key: string; text: string; is_correct: number }[] | undefined): OptionRow[] {
  if (!options || options.length === 0) return defaultOptions()
  return options.map((o) => ({
    key: (o.key || 'A').slice(0, 1).toUpperCase(),
    text: o.text || '',
    is_correct: o.is_correct ? 1 : 0,
  }))
}

function questionToForm(q: AdminQuestion): QuestionForm {
  return {
    id: q.id,
    question_type: q.question_type,
    battle_id: q.battle_id === null ? '' : String(q.battle_id),
    person_id: q.person_id === null ? '' : String(q.person_id),
    difficulty: q.difficulty,
    title_zh: q.title_zh ?? '',
    title_en: q.title_en ?? '',
    explain_zh: q.explain_zh ?? '',
    explain_en: q.explain_en ?? '',
    options_zh: toRows(q.options_zh),
    options_en: toRows(q.options_en),
  }
}

function draftToForm(d: Draft): QuestionForm {
  return {
    id: null,
    question_type: d.question_type || 1,
    battle_id: d.battle_id === null || d.battle_id === undefined ? '' : String(d.battle_id),
    person_id: d.person_id === null || d.person_id === undefined ? '' : String(d.person_id),
    difficulty: d.difficulty || 1,
    title_zh: d.title_zh ?? '',
    title_en: d.title_en ?? '',
    explain_zh: d.explain_zh ?? '',
    explain_en: d.explain_en ?? '',
    options_zh: toRows(d.options_zh),
    options_en: toRows(d.options_en),
  }
}

/** 去掉空行并补齐选项字母 */
function normalizeRows(rows: OptionRow[]): { key: string; text: string; is_correct: number }[] {
  return rows
    .filter((r) => r.text.trim() !== '')
    .map((r, i) => ({
      key: (r.key || LETTERS[i] || 'A').slice(0, 1).toUpperCase(),
      text: r.text.trim(),
      is_correct: r.is_correct ? 1 : 0,
    }))
}

function correctKeys(q: AdminQuestion): string {
  return (q.options_zh || [])
    .filter((o) => o.is_correct === 1)
    .map((o) => o.key)
    .join('')
}

export default function QuestionsTab({ lang }: { lang: Lang }) {
  const [kwInput, setKwInput] = useState('')
  const [kw, setKw] = useState('')
  const [auditFilter, setAuditFilter] = useState('all')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [form, setForm] = useState<QuestionForm | null>(null)
  const [formError, setFormError] = useState('')
  const [saving, setSaving] = useState(false)
  const [pendingDelete, setPendingDelete] = useState<AdminQuestion | null>(null)
  const [deleting, setDeleting] = useState(false)

  // LLM 辅助出题
  const [genOpen, setGenOpen] = useState(false)
  const [genBattle, setGenBattle] = useState('')
  const [genCount, setGenCount] = useState('3')
  const [genLoading, setGenLoading] = useState(false)
  const [genError, setGenError] = useState('')
  const [drafts, setDrafts] = useState<Draft[] | null>(null)
  const [draftIndex, setDraftIndex] = useState(0)
  const [draftNote, setDraftNote] = useState('')

  const list = useList<AdminQuestion>(
    `${kw}|${auditFilter}`,
    (page, pageSize) =>
      adminApi.questions({
        keyword: kw || undefined,
        audit_status: auditFilter === 'all' ? undefined : Number(auditFilter),
        page,
        page_size: pageSize,
      }),
    10,
  )

  const openCreate = () => {
    setFormError('')
    setDrafts(null)
    setDraftNote('')
    setForm(emptyQuestion())
  }

  const openEdit = (q: AdminQuestion) => {
    setFormError('')
    setDrafts(null)
    setDraftNote('')
    setForm(questionToForm(q))
  }

  const audit = async (q: AdminQuestion, status: number) => {
    setError('')
    try {
      await adminApi.auditQuestion(q.id, status)
      setNotice(
        status === 1
          ? tt(lang, '题目已审核通过', 'Question approved')
          : tt(lang, '题目已驳回', 'Question rejected'),
      )
      list.reload()
    } catch (e) {
      setError(errText(e, lang))
    }
  }

  const save = async () => {
    if (!form) return
    const titleZh = form.title_zh.trim()
    if (!titleZh) {
      setFormError(tt(lang, '中文题干不能为空', 'The Chinese question text is required'))
      return
    }
    const optionsZh = normalizeRows(form.options_zh)
    if (optionsZh.length < 2) {
      setFormError(tt(lang, '至少需要 2 个有效选项', 'At least 2 valid options are required'))
      return
    }
    const rightCount = optionsZh.filter((o) => o.is_correct === 1).length
    if (rightCount === 0) {
      setFormError(tt(lang, '请至少标记 1 个正确答案', 'Mark at least one correct option'))
      return
    }
    if (form.question_type !== 2 && rightCount > 1) {
      setFormError(
        tt(lang, '单选 / 判断题只能有 1 个正确答案', 'Single-choice and true-false questions allow only one correct option'),
      )
      return
    }
    const optionsEn = normalizeRows(form.options_en)

    const body: Partial<AdminQuestion> = {
      question_type: form.question_type,
      difficulty: form.difficulty,
      battle_id: form.battle_id.trim() ? Number(form.battle_id) : null,
      person_id: form.person_id.trim() ? Number(form.person_id) : null,
      title_zh: titleZh,
      title_en: form.title_en.trim() || null,
      explain_zh: form.explain_zh,
      explain_en: form.explain_en,
      options_zh: optionsZh,
      options_en: optionsEn.length > 0 ? optionsEn : undefined,
    }

    setSaving(true)
    setFormError('')
    try {
      if (form.id === null) {
        await adminApi.createQuestion(body)
        setNotice(
          tt(
            lang,
            '题目已创建（待审核状态，审核通过后前台可见）',
            'Question created (pending review; visible after approval)',
          ),
        )
      } else {
        await adminApi.updateQuestion(form.id, body)
        setNotice(tt(lang, '题目已保存', 'Question saved'))
      }
      setForm(null)
      list.reload(form.id === null ? 1 : undefined)
    } catch (e) {
      setFormError(errText(e, lang))
    } finally {
      setSaving(false)
    }
  }

  const doDelete = async () => {
    if (!pendingDelete) return
    setDeleting(true)
    try {
      await adminApi.deleteQuestion(pendingDelete.id)
      setNotice(tt(lang, '题目已删除', 'Question deleted'))
      setPendingDelete(null)
      list.reload()
    } catch (e) {
      setError(errText(e, lang))
      setPendingDelete(null)
    } finally {
      setDeleting(false)
    }
  }

  const runGenerate = async () => {
    const bid = Number(genBattle)
    const cnt = Number(genCount)
    if (!genBattle.trim() || !Number.isFinite(bid) || bid <= 0) {
      setGenError(tt(lang, '请填写有效的关联战斗 ID', 'Please provide a valid battle ID'))
      return
    }
    if (!Number.isFinite(cnt) || cnt < 1 || cnt > 20) {
      setGenError(tt(lang, '生成数量需在 1~20 之间', 'Count must be between 1 and 20'))
      return
    }
    setGenLoading(true)
    setGenError('')
    try {
      const res = await adminApi.generateQuestions({ battle_id: bid, count: cnt, lang })
      if (!res.items || res.items.length === 0) {
        setGenError(tt(lang, 'LLM 未返回可用初稿，请稍后重试', 'The LLM returned no drafts, please retry'))
        return
      }
      setDrafts(res.items)
      setDraftIndex(0)
      setDraftNote(res.note || '')
      setForm(draftToForm(res.items[0]))
      setFormError('')
      setGenOpen(false)
      setNotice(
        tt(
          lang,
          'LLM 初稿已填入编辑表单（尚未提交），请人工复核后再保存。',
          'LLM drafts were loaded into the editor (not submitted). Review them before saving.',
        ),
      )
    } catch (e) {
      setGenError(errText(e, lang))
    } finally {
      setGenLoading(false)
    }
  }

  const switchDraft = (index: number) => {
    if (!drafts || !drafts[index]) return
    setDraftIndex(index)
    setForm(draftToForm(drafts[index]))
  }

  const setOption = (
    which: 'options_zh' | 'options_en',
    index: number,
    patch: Partial<OptionRow>,
  ) => {
    if (!form) return
    setForm({
      ...form,
      [which]: form[which].map((row, i) => (i === index ? { ...row, ...patch } : row)),
    })
  }

  const addOption = (which: 'options_zh' | 'options_en') => {
    if (!form) return
    const rows = form[which]
    if (rows.length >= LETTERS.length) return
    const key = LETTERS[rows.length] || 'A'
    setForm({ ...form, [which]: [...rows, { key, text: '', is_correct: 0 }] })
  }

  const removeOption = (which: 'options_zh' | 'options_en', index: number) => {
    if (!form) return
    const rows = form[which].filter((_, i) => i !== index)
    setForm({ ...form, [which]: rows.length > 0 ? rows : defaultOptions() })
  }

  const renderOptions = (which: 'options_zh' | 'options_en', label: string) => {
    if (!form) return null
    return (
      <div style={{ marginBottom: 8 }}>
        <span className="admin-field-label">{label}</span>
        {form[which].map((row, i) => (
          <div className="opt-row" key={`${which}-${i}`}>
            <input
              className="admin-input opt-key"
              type="text"
              maxLength={1}
              value={row.key}
              onChange={(e) => setOption(which, i, { key: e.target.value.toUpperCase() })}
            />
            <input
              className="admin-input opt-text"
              type="text"
              value={row.text}
              placeholder={tt(lang, '选项内容', 'Option text')}
              onChange={(e) => setOption(which, i, { text: e.target.value })}
            />
            <label className="admin-check">
              <input
                type="checkbox"
                checked={row.is_correct === 1}
                onChange={(e) => setOption(which, i, { is_correct: e.target.checked ? 1 : 0 })}
              />
              {tt(lang, '正确答案', 'Correct')}
            </label>
            <button
              className="admin-btn sm danger"
              type="button"
              onClick={() => removeOption(which, i)}
              aria-label={tt(lang, '删除选项', 'Remove option')}
            >
              ×
            </button>
          </div>
        ))}
        <button
          className="admin-btn sm ghost"
          type="button"
          onClick={() => addOption(which)}
          disabled={form[which].length >= LETTERS.length}
        >
          + {tt(lang, '增加选项', 'Add option')}
        </button>
      </div>
    )
  }

  return (
    <div>
      <h3 className="admin-page-title">{tt(lang, '题库管理', 'Question bank')}</h3>
      <p className="admin-page-desc">
        {tt(
          lang,
          '维护单选 / 多选 / 判断题，支持中英双语题干与选项、史实审核与 LLM 辅助生成初稿。',
          'Manage single-choice, multiple-choice and true/false questions with bilingual texts and options, review workflow and LLM-assisted drafts.',
        )}
      </p>

      {error && <TipBar kind="error" text={error} onClose={() => setError('')} />}
      {notice && <TipBar kind="ok" text={notice} onClose={() => setNotice('')} />}
      {list.error ? (
        <TipBar kind="error" text={errText(list.error, lang)} onClose={() => list.setError(null)} />
      ) : null}

      <div className="admin-toolbar">
        <input
          className="admin-input grow"
          type="text"
          value={kwInput}
          placeholder={tt(lang, '搜索题干关键词', 'Search question text')}
          onChange={(e) => setKwInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') setKw(kwInput.trim())
          }}
        />
        <select className="admin-select" value={auditFilter} onChange={(e) => setAuditFilter(e.target.value)}>
          <option value="all">{tt(lang, '全部审核状态', 'All audit states')}</option>
          <option value="0">{tt(lang, '待审核', 'Pending')}</option>
          <option value="1">{tt(lang, '已审核', 'Approved')}</option>
          <option value="2">{tt(lang, '已驳回', 'Rejected')}</option>
        </select>
        <button className="admin-btn" type="button" onClick={() => setKw(kwInput.trim())}>
          {tt(lang, '搜索', 'Search')}
        </button>
        <button
          className="admin-btn ghost"
          type="button"
          onClick={() => {
            setKwInput('')
            setKw('')
            setAuditFilter('all')
          }}
        >
          {tt(lang, '重置', 'Reset')}
        </button>
        <button className="admin-btn ghost" type="button" onClick={() => setGenOpen(true)}>
          🤖 {tt(lang, 'LLM 辅助出题', 'LLM draft')}
        </button>
        <button className="admin-btn primary" type="button" onClick={openCreate}>
          + {tt(lang, '新建题目', 'New question')}
        </button>
      </div>

      {list.loading ? (
        <Loading lang={lang} />
      ) : list.list.length === 0 ? (
        <Empty lang={lang} text={tt(lang, '暂无题目数据', 'No questions yet')} />
      ) : (
        <>
          <div className="admin-table-wrap">
            <table className="admin-table">
              <thead>
                <tr>
                  <th className="nowrap">ID</th>
                  <th className="nowrap">{tt(lang, '题型', 'Type')}</th>
                  <th className="nowrap">{tt(lang, '难度', 'Level')}</th>
                  <th className="nowrap">{tt(lang, '战斗ID', 'Battle')}</th>
                  <th>{tt(lang, '题干', 'Question')}</th>
                  <th className="nowrap">{tt(lang, '审核', 'Audit')}</th>
                  <th className="nowrap">{tt(lang, '操作', 'Actions')}</th>
                </tr>
              </thead>
              <tbody>
                {list.list.map((q) => (
                  <tr key={q.id}>
                    <td className="nowrap">{q.id}</td>
                    <td className="nowrap">{questionTypeLabel(q.question_type, lang)}</td>
                    <td className="nowrap">{difficultyLabel(q.difficulty, lang)}</td>
                    <td className="nowrap">{q.battle_id ?? '—'}</td>
                    <td>
                      <span className="admin-cell-strong">{q.title_zh || '—'}</span>
                      <span className="admin-cell-sub">{q.title_en || '—'}</span>
                      <span className="admin-cell-sub">
                        {tt(lang, '正确选项：', 'Correct: ')}
                        {correctKeys(q) || '—'}
                      </span>
                    </td>
                    <td className="nowrap">
                      <AuditBadge value={q.audit_status} lang={lang} />
                    </td>
                    <td className="nowrap">
                      <div className="admin-btn-row">
                        <button className="admin-btn sm" type="button" onClick={() => openEdit(q)}>
                          {tt(lang, '编辑', 'Edit')}
                        </button>
                        <button
                          className="admin-btn sm ghost"
                          type="button"
                          disabled={q.audit_status === 1}
                          onClick={() => void audit(q, 1)}
                        >
                          {tt(lang, '通过', 'Approve')}
                        </button>
                        <button
                          className="admin-btn sm ghost"
                          type="button"
                          disabled={q.audit_status === 2}
                          onClick={() => void audit(q, 2)}
                        >
                          {tt(lang, '驳回', 'Reject')}
                        </button>
                        <button className="admin-btn sm danger" type="button" onClick={() => setPendingDelete(q)}>
                          {tt(lang, '删除', 'Delete')}
                        </button>
                      </div>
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

      {/* LLM 辅助出题参数弹窗 */}
      {genOpen && (
        <Modal
          title={tt(lang, 'LLM 辅助出题', 'LLM-assisted drafting')}
          onClose={() => setGenOpen(false)}
          size="small"
          footer={
            <>
              <button className="admin-btn ghost" type="button" onClick={() => setGenOpen(false)} disabled={genLoading}>
                {tt(lang, '取消', 'Cancel')}
              </button>
              <button className="admin-btn primary" type="button" onClick={() => void runGenerate()} disabled={genLoading}>
                {genLoading ? tt(lang, '生成中…', 'Generating…') : tt(lang, '生成初稿', 'Generate drafts')}
              </button>
            </>
          }
        >
          <div className="admin-tip warn">
            <span>
              {tt(
                lang,
                'LLM 初稿仅供人工复核，生成的题目不会自动入库；保存前请核对史实与选项。',
                'LLM drafts must be human-reviewed. Generated questions are never saved automatically.',
              )}
            </span>
          </div>
          {genError && <TipBar kind="error" text={genError} onClose={() => setGenError('')} />}
          {genLoading && <Loading lang={lang} text={tt(lang, '正在调用大模型出题，请稍候…', 'Calling the LLM, please wait…')} />}
          <div className="admin-form">
            <FormRow label={tt(lang, '关联战斗 ID', 'Battle ID')}>
              <input
                type="number"
                value={genBattle}
                onChange={(e) => setGenBattle(e.target.value)}
                placeholder="1"
              />
            </FormRow>
            <FormRow label={tt(lang, '生成数量', 'Draft count')}>
              <input
                type="number"
                min={1}
                max={20}
                value={genCount}
                onChange={(e) => setGenCount(e.target.value)}
              />
            </FormRow>
          </div>
        </Modal>
      )}

      {/* 题目编辑弹窗 */}
      {form && (
        <Modal
          title={
            form.id === null
              ? tt(lang, '新建题目', 'New question')
              : `${tt(lang, '编辑题目', 'Edit question')} #${form.id}`
          }
          onClose={() => {
            setForm(null)
            setDrafts(null)
          }}
          size="wide"
          footer={
            <>
              <button
                className="admin-btn ghost"
                type="button"
                onClick={() => {
                  setForm(null)
                  setDrafts(null)
                }}
                disabled={saving}
              >
                {tt(lang, '取消', 'Cancel')}
              </button>
              <button className="admin-btn primary" type="button" onClick={() => void save()} disabled={saving}>
                {saving ? tt(lang, '保存中…', 'Saving…') : tt(lang, '保存', 'Save')}
              </button>
            </>
          }
        >
          {formError && <TipBar kind="error" text={formError} onClose={() => setFormError('')} />}
          {drafts && (
            <TipBar
              kind="warn"
              text={`${tt(lang, '⚠ LLM 初稿，必须人工复核后入库', '⚠ LLM draft — human review is mandatory before saving')}${
                draftNote ? ` · ${draftNote}` : ''
              }`}
              onClose={() => setDrafts(null)}
            />
          )}
          {drafts && drafts.length > 1 && (
            <div className="admin-inline" style={{ marginBottom: 12 }}>
              <span className="admin-field-label" style={{ margin: 0 }}>
                {tt(lang, '切换初稿', 'Switch draft')}
              </span>
              <select
                className="admin-select"
                style={{ width: 180 }}
                value={draftIndex}
                onChange={(e) => switchDraft(Number(e.target.value))}
              >
                {drafts.map((_, i) => (
                  <option key={i} value={i}>
                    {tt(lang, `初稿 ${i + 1}`, `Draft ${i + 1}`)}
                  </option>
                ))}
              </select>
            </div>
          )}

          <Collapse title={tt(lang, '题目属性', 'Question attributes')} defaultOpen>
            <div className="admin-form">
              <div className="admin-form-grid">
                <FormRow label={tt(lang, '题型', 'Type')}>
                  <select
                    className="admin-select"
                    value={form.question_type}
                    onChange={(e) => setForm({ ...form, question_type: Number(e.target.value) })}
                  >
                    <option value={1}>{questionTypeLabel(1, lang)}</option>
                    <option value={2}>{questionTypeLabel(2, lang)}</option>
                    <option value={3}>{questionTypeLabel(3, lang)}</option>
                  </select>
                </FormRow>
                <FormRow label={tt(lang, '难度', 'Difficulty')}>
                  <select
                    className="admin-select"
                    value={form.difficulty}
                    onChange={(e) => setForm({ ...form, difficulty: Number(e.target.value) })}
                  >
                    <option value={1}>{difficultyLabel(1, lang)}</option>
                    <option value={2}>{difficultyLabel(2, lang)}</option>
                    <option value={3}>{difficultyLabel(3, lang)}</option>
                  </select>
                </FormRow>
                <FormRow label={tt(lang, '关联战斗 ID', 'Battle ID')}>
                  <input
                    type="number"
                    value={form.battle_id}
                    onChange={(e) => setForm({ ...form, battle_id: e.target.value })}
                  />
                </FormRow>
                <FormRow label={tt(lang, '关联人物 ID', 'Person ID')}>
                  <input
                    type="number"
                    value={form.person_id}
                    onChange={(e) => setForm({ ...form, person_id: e.target.value })}
                  />
                </FormRow>
              </div>
            </div>
          </Collapse>

          <Collapse title={tt(lang, '中文题干与解析', 'Chinese question & explanation')} defaultOpen>
            <div className="admin-form">
              <FormRow label={tt(lang, '题干（中）', 'Question (zh)')}>
                <textarea
                  value={form.title_zh}
                  onChange={(e) => setForm({ ...form, title_zh: e.target.value })}
                />
              </FormRow>
              <FormRow label={tt(lang, '解析（中）', 'Explanation (zh)')}>
                <textarea
                  value={form.explain_zh}
                  onChange={(e) => setForm({ ...form, explain_zh: e.target.value })}
                />
              </FormRow>
              <FormRow label={tt(lang, '选项（中）', 'Options (zh)')}>
                <div>{renderOptions('options_zh', tt(lang, 'A/B/C/D 选项', 'Options A/B/C/D'))}</div>
              </FormRow>
            </div>
          </Collapse>

          <Collapse title={tt(lang, 'English question & explanation', 'English question & explanation')}>
            <div className="admin-form">
              <FormRow label={tt(lang, '题干（英）', 'Question (en)')}>
                <textarea
                  value={form.title_en}
                  onChange={(e) => setForm({ ...form, title_en: e.target.value })}
                />
              </FormRow>
              <FormRow label={tt(lang, '解析（英）', 'Explanation (en)')}>
                <textarea
                  value={form.explain_en}
                  onChange={(e) => setForm({ ...form, explain_en: e.target.value })}
                />
              </FormRow>
              <FormRow label={tt(lang, '选项（英）', 'Options (en)')}>
                <div>{renderOptions('options_en', tt(lang, '英文选项（可选）', 'English options (optional)'))}</div>
              </FormRow>
            </div>
          </Collapse>
        </Modal>
      )}

      {pendingDelete && (
        <Confirm
          lang={lang}
          busy={deleting}
          text={tt(
            lang,
            `确认删除题目 #${pendingDelete.id}「${pendingDelete.title_zh}」？删除后前台不再展示。`,
            `Delete question #${pendingDelete.id} "${pendingDelete.title_en || pendingDelete.title_zh}"? It will no longer be shown.`,
          )}
          onOk={() => void doDelete()}
          onCancel={() => setPendingDelete(null)}
        />
      )}
    </div>
  )
}
