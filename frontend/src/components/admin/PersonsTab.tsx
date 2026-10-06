// A04 长征人物管理：列表 + 搜索 + 新建/编辑/上下架/删除（长表单分组折叠）
import { useState } from 'react'
import { adminApi } from '../../api'
import type { AdminPerson } from '../../types'
import {
  Collapse,
  Confirm,
  Empty,
  EnableBadge,
  FormRow,
  Loading,
  Modal,
  Pager,
  TipBar,
  errText,
  tt,
  useList,
  type Lang,
} from './common'

interface PersonForm {
  id: number | null
  name_zh: string
  name_en: string
  avatar_url: string
  birth_date: string
  native_place: string
  duty: string
  troop: string
  enable: number
  life_brief_zh: string
  life_brief_en: string
  march_story_zh: string
  march_story_en: string
  history_evaluation_zh: string
  history_evaluation_en: string
}

function emptyPerson(): PersonForm {
  return {
    id: null,
    name_zh: '',
    name_en: '',
    avatar_url: '',
    birth_date: '',
    native_place: '',
    duty: '',
    troop: '',
    enable: 1,
    life_brief_zh: '',
    life_brief_en: '',
    march_story_zh: '',
    march_story_en: '',
    history_evaluation_zh: '',
    history_evaluation_en: '',
  }
}

function personToForm(p: AdminPerson): PersonForm {
  return {
    id: p.id,
    name_zh: p.name_zh ?? '',
    name_en: p.name_en ?? '',
    avatar_url: p.avatar_url ?? '',
    birth_date: p.birth_date ?? '',
    native_place: p.native_place ?? '',
    duty: p.duty ?? '',
    troop: p.troop ?? '',
    enable: p.enable,
    life_brief_zh: p.life_brief_zh ?? '',
    life_brief_en: p.life_brief_en ?? '',
    march_story_zh: p.march_story_zh ?? '',
    march_story_en: p.march_story_en ?? '',
    history_evaluation_zh: p.history_evaluation_zh ?? '',
    history_evaluation_en: p.history_evaluation_en ?? '',
  }
}

export default function PersonsTab({ lang }: { lang: Lang }) {
  const [kwInput, setKwInput] = useState('')
  const [kw, setKw] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [form, setForm] = useState<PersonForm | null>(null)
  const [formError, setFormError] = useState('')
  const [saving, setSaving] = useState(false)
  const [pendingDelete, setPendingDelete] = useState<AdminPerson | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [busyId, setBusyId] = useState<number | null>(null)

  const list = useList<AdminPerson>(
    kw,
    (page, pageSize) => adminApi.persons({ keyword: kw || undefined, page, page_size: pageSize }),
    10,
  )

  const loadError = list.error ? errText(list.error, lang) : ''

  const openCreate = () => {
    setFormError('')
    setForm(emptyPerson())
  }

  const openEdit = (p: AdminPerson) => {
    setFormError('')
    setForm(personToForm(p))
  }

  const save = async () => {
    if (!form) return
    const nameZh = form.name_zh.trim()
    if (!nameZh) {
      setFormError(tt(lang, '人物中文姓名不能为空', 'The Chinese name is required'))
      return
    }
    const body: Partial<AdminPerson> = {
      name_zh: nameZh,
      name_en: form.name_en.trim() || null,
      avatar_url: form.avatar_url.trim() || null,
      birth_date: form.birth_date.trim() || null,
      native_place: form.native_place.trim() || null,
      duty: form.duty.trim() || null,
      troop: form.troop.trim() || null,
      enable: form.enable,
      life_brief_zh: form.life_brief_zh,
      life_brief_en: form.life_brief_en,
      march_story_zh: form.march_story_zh,
      march_story_en: form.march_story_en,
      history_evaluation_zh: form.history_evaluation_zh,
      history_evaluation_en: form.history_evaluation_en,
    }
    setSaving(true)
    setFormError('')
    try {
      if (form.id === null) {
        await adminApi.createPerson(body)
        setNotice(tt(lang, '人物已创建', 'Person created'))
      } else {
        await adminApi.updatePerson(form.id, body)
        setNotice(tt(lang, '人物档案已保存', 'Person record saved'))
      }
      setForm(null)
      list.reload(form.id === null ? 1 : undefined)
    } catch (e) {
      setFormError(errText(e, lang))
    } finally {
      setSaving(false)
    }
  }

  const toggleEnable = async (p: AdminPerson) => {
    setBusyId(p.id)
    setError('')
    try {
      await adminApi.updatePerson(p.id, { enable: p.enable === 1 ? 0 : 1 })
      setNotice(
        p.enable === 1 ? tt(lang, '人物已下架', 'Person unpublished') : tt(lang, '人物已上架', 'Person published'),
      )
      list.reload()
    } catch (e) {
      setError(errText(e, lang))
    } finally {
      setBusyId(null)
    }
  }

  const doDelete = async () => {
    if (!pendingDelete) return
    setDeleting(true)
    try {
      await adminApi.deletePerson(pendingDelete.id)
      setNotice(tt(lang, '人物已删除', 'Person deleted'))
      setPendingDelete(null)
      list.reload()
    } catch (e) {
      setError(errText(e, lang))
      setPendingDelete(null)
    } finally {
      setDeleting(false)
    }
  }

  return (
    <div>
      <h3 className="admin-page-title">{tt(lang, '长征人物管理', 'Long March persons')}</h3>
      <p className="admin-page-desc">
        {tt(
          lang,
          '维护人物档案：中英双语姓名、生平、长征事迹、历史评价与肖像、生卒、籍贯、职务、部队。',
          'Manage person records: bilingual names, life brief, Long March story, historical evaluation, portrait, dates, native place, duty and troop.',
        )}
      </p>

      {error && <TipBar kind="error" text={error} onClose={() => setError('')} />}
      {notice && <TipBar kind="ok" text={notice} onClose={() => setNotice('')} />}
      {list.error ? <TipBar kind="error" text={loadError} onClose={() => list.setError(null)} /> : null}

      <div className="admin-toolbar">
        <input
          className="admin-input grow"
          type="text"
          value={kwInput}
          placeholder={tt(lang, '搜索人物姓名（中/英）', 'Search person name (zh/en)')}
          onChange={(e) => setKwInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') setKw(kwInput.trim())
          }}
        />
        <button className="admin-btn" type="button" onClick={() => setKw(kwInput.trim())}>
          {tt(lang, '搜索', 'Search')}
        </button>
        <button
          className="admin-btn ghost"
          type="button"
          onClick={() => {
            setKwInput('')
            setKw('')
          }}
        >
          {tt(lang, '重置', 'Reset')}
        </button>
        <button className="admin-btn primary" type="button" onClick={openCreate}>
          + {tt(lang, '新建人物', 'New person')}
        </button>
      </div>

      {list.loading ? (
        <Loading lang={lang} />
      ) : list.list.length === 0 ? (
        <Empty lang={lang} text={tt(lang, '暂无人物数据', 'No persons yet')} />
      ) : (
        <>
          <div className="admin-table-wrap">
            <table className="admin-table">
              <thead>
                <tr>
                  <th className="nowrap">ID</th>
                  <th className="nowrap">{tt(lang, '肖像', 'Portrait')}</th>
                  <th>{tt(lang, '姓名', 'Name')}</th>
                  <th className="nowrap">{tt(lang, '职务', 'Duty')}</th>
                  <th className="nowrap">{tt(lang, '部队', 'Troop')}</th>
                  <th className="nowrap">{tt(lang, '生卒/籍贯', 'Dates / origin')}</th>
                  <th className="nowrap">{tt(lang, '状态', 'Status')}</th>
                  <th className="nowrap">{tt(lang, '操作', 'Actions')}</th>
                </tr>
              </thead>
              <tbody>
                {list.list.map((p) => (
                  <tr key={p.id}>
                    <td className="nowrap">{p.id}</td>
                    <td className="nowrap">
                      {p.avatar_url ? (
                        <img
                          className="portrait-thumb"
                          src={p.avatar_url}
                          alt={p.name_zh || ''}
                          loading="lazy"
                          onError={(e) => {
                            e.currentTarget.style.visibility = 'hidden'
                          }}
                        />
                      ) : (
                        <span className="badge mute">—</span>
                      )}
                    </td>
                    <td>
                      <span className="admin-cell-strong">{p.name_zh || '—'}</span>
                      <span className="admin-cell-sub">{p.name_en || '—'}</span>
                    </td>
                    <td>{p.duty || '—'}</td>
                    <td>{p.troop || '—'}</td>
                    <td className="nowrap">
                      {p.birth_date || '—'}
                      <span className="admin-cell-sub">{p.native_place || '—'}</span>
                    </td>
                    <td className="nowrap">
                      <EnableBadge value={p.enable} lang={lang} />
                    </td>
                    <td className="nowrap">
                      <div className="admin-btn-row">
                        <button className="admin-btn sm" type="button" onClick={() => openEdit(p)}>
                          {tt(lang, '编辑', 'Edit')}
                        </button>
                        <button
                          className="admin-btn sm ghost"
                          type="button"
                          disabled={busyId === p.id}
                          onClick={() => void toggleEnable(p)}
                        >
                          {p.enable === 1 ? tt(lang, '下架', 'Unpublish') : tt(lang, '上架', 'Publish')}
                        </button>
                        <button className="admin-btn sm danger" type="button" onClick={() => setPendingDelete(p)}>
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

      {form && (
        <Modal
          title={
            form.id === null
              ? tt(lang, '新建人物', 'New person')
              : `${tt(lang, '编辑人物', 'Edit person')} #${form.id}`
          }
          onClose={() => setForm(null)}
          size="wide"
          footer={
            <>
              <button className="admin-btn ghost" type="button" onClick={() => setForm(null)} disabled={saving}>
                {tt(lang, '取消', 'Cancel')}
              </button>
              <button className="admin-btn primary" type="button" onClick={() => void save()} disabled={saving}>
                {saving ? tt(lang, '保存中…', 'Saving…') : tt(lang, '保存', 'Save')}
              </button>
            </>
          }
        >
          {formError && <TipBar kind="error" text={formError} onClose={() => setFormError('')} />}

          <Collapse title={tt(lang, '基础档案', 'Basic profile')} defaultOpen>
            <div className="admin-form">
              <FormRow label={tt(lang, '中文姓名', 'Name (zh)')}>
                <input
                  type="text"
                  value={form.name_zh}
                  onChange={(e) => setForm({ ...form, name_zh: e.target.value })}
                />
              </FormRow>
              <FormRow label={tt(lang, '英文姓名', 'Name (en)')}>
                <input
                  type="text"
                  value={form.name_en}
                  onChange={(e) => setForm({ ...form, name_en: e.target.value })}
                />
              </FormRow>
              <FormRow label={tt(lang, '肖像 URL', 'Portrait URL')}>
                <input
                  type="text"
                  value={form.avatar_url}
                  placeholder="/static/persons/xxx.jpg"
                  onChange={(e) => setForm({ ...form, avatar_url: e.target.value })}
                />
              </FormRow>
              <div className="admin-form-grid">
                <FormRow label={tt(lang, '生卒 / 生日', 'Birth date')}>
                  <input
                    type="text"
                    value={form.birth_date}
                    placeholder="1893-12-26"
                    onChange={(e) => setForm({ ...form, birth_date: e.target.value })}
                  />
                </FormRow>
                <FormRow label={tt(lang, '籍贯', 'Native place')}>
                  <input
                    type="text"
                    value={form.native_place}
                    onChange={(e) => setForm({ ...form, native_place: e.target.value })}
                  />
                </FormRow>
                <FormRow label={tt(lang, '职务', 'Duty')}>
                  <input
                    type="text"
                    value={form.duty}
                    onChange={(e) => setForm({ ...form, duty: e.target.value })}
                  />
                </FormRow>
                <FormRow label={tt(lang, '所属部队', 'Troop')}>
                  <input
                    type="text"
                    value={form.troop}
                    onChange={(e) => setForm({ ...form, troop: e.target.value })}
                  />
                </FormRow>
              </div>
              <FormRow label={tt(lang, '上下架', 'Published')}>
                <label className="admin-check">
                  <input
                    type="checkbox"
                    checked={form.enable === 1}
                    onChange={(e) => setForm({ ...form, enable: e.target.checked ? 1 : 0 })}
                  />
                  {tt(lang, '前台展示该人物', 'Show this person publicly')}
                </label>
              </FormRow>
            </div>
          </Collapse>

          <Collapse title={tt(lang, '生平简介（中 / 英）', 'Life brief (zh / en)')}>
            <div className="admin-form">
              <FormRow label={tt(lang, '生平（中）', 'Life (zh)')}>
                <textarea
                  value={form.life_brief_zh}
                  onChange={(e) => setForm({ ...form, life_brief_zh: e.target.value })}
                />
              </FormRow>
              <FormRow label={tt(lang, '生平（英）', 'Life (en)')}>
                <textarea
                  value={form.life_brief_en}
                  onChange={(e) => setForm({ ...form, life_brief_en: e.target.value })}
                />
              </FormRow>
            </div>
          </Collapse>

          <Collapse title={tt(lang, '长征事迹（中 / 英）', 'Long March story (zh / en)')}>
            <div className="admin-form">
              <FormRow label={tt(lang, '事迹（中）', 'Story (zh)')}>
                <textarea
                  value={form.march_story_zh}
                  onChange={(e) => setForm({ ...form, march_story_zh: e.target.value })}
                />
              </FormRow>
              <FormRow label={tt(lang, '事迹（英）', 'Story (en)')}>
                <textarea
                  value={form.march_story_en}
                  onChange={(e) => setForm({ ...form, march_story_en: e.target.value })}
                />
              </FormRow>
            </div>
          </Collapse>

          <Collapse title={tt(lang, '历史评价（中 / 英）', 'Historical evaluation (zh / en)')}>
            <div className="admin-form">
              <FormRow label={tt(lang, '评价（中）', 'Evaluation (zh)')}>
                <textarea
                  value={form.history_evaluation_zh}
                  onChange={(e) => setForm({ ...form, history_evaluation_zh: e.target.value })}
                />
              </FormRow>
              <FormRow label={tt(lang, '评价（英）', 'Evaluation (en)')}>
                <textarea
                  value={form.history_evaluation_en}
                  onChange={(e) => setForm({ ...form, history_evaluation_en: e.target.value })}
                />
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
            `确认删除人物「${pendingDelete.name_zh || pendingDelete.id}」？删除后前台不再展示。`,
            `Delete person "${pendingDelete.name_en || pendingDelete.name_zh || pendingDelete.id}"? It will no longer be shown on the site.`,
          )}
          onOk={() => void doDelete()}
          onCancel={() => setPendingDelete(null)}
        />
      )}

    </div>
  )
}
