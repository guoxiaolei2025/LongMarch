// A06 素材资源库：图片/音频/视频统一管理，支持本地文件上传（base64）与手工 URL，含版权与审核
import { useRef, useState } from 'react'
import { adminApi } from '../../api'
import type { AssetItem } from '../../types'
import {
  AuditBadge,
  Confirm,
  Empty,
  FormRow,
  Loading,
  Modal,
  Pager,
  TipBar,
  assetTypeLabel,
  errText,
  fmtTime,
  tt,
  useList,
  type Lang,
} from './common'

interface AssetForm {
  id: number | null
  asset_type: number
  asset_url: string
  asset_name: string
  name_zh: string
  name_en: string
  desc_zh: string
  desc_en: string
  subtitle_zh_url: string
  subtitle_en_url: string
  copyright_desc: string
}

function emptyAsset(): AssetForm {
  return {
    id: null,
    asset_type: 1,
    asset_url: '',
    asset_name: '',
    name_zh: '',
    name_en: '',
    desc_zh: '',
    desc_en: '',
    subtitle_zh_url: '',
    subtitle_en_url: '',
    copyright_desc: '',
  }
}

function assetToForm(a: AssetItem): AssetForm {
  return {
    id: a.id,
    asset_type: a.asset_type,
    asset_url: a.asset_url ?? '',
    asset_name: a.asset_name ?? '',
    name_zh: a.name_zh ?? '',
    name_en: a.name_en ?? '',
    desc_zh: a.desc_zh ?? '',
    desc_en: a.desc_en ?? '',
    subtitle_zh_url: a.subtitle_zh_url ?? '',
    subtitle_en_url: a.subtitle_en_url ?? '',
    copyright_desc: a.copyright_desc ?? '',
  }
}

/** 读取本地文件为 base64（去掉 data:...;base64, 前缀） */
function readBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => {
      const raw = String(reader.result || '')
      const pos = raw.indexOf(',')
      resolve(pos >= 0 ? raw.slice(pos + 1) : raw)
    }
    reader.onerror = () => reject(new Error('读取本地文件失败 / Failed to read the local file'))
    reader.readAsDataURL(file)
  })
}

function guessType(file: File, fallback: number): number {
  const mime = file.type || ''
  if (mime.startsWith('image/')) return 1
  if (mime.startsWith('audio/')) return 2
  if (mime.startsWith('video/')) return 3
  return fallback
}

function formatSize(bytes: number | null): string {
  if (!bytes || bytes <= 0) return '—'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`
}

export default function AssetsTab({ lang }: { lang: Lang }) {
  const [kwInput, setKwInput] = useState('')
  const [kw, setKw] = useState('')
  const [typeFilter, setTypeFilter] = useState('all')
  const [auditFilter, setAuditFilter] = useState('all')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [form, setForm] = useState<AssetForm | null>(null)
  const [formError, setFormError] = useState('')
  const [saving, setSaving] = useState(false)
  const [pendingDelete, setPendingDelete] = useState<AssetItem | null>(null)
  const [deleting, setDeleting] = useState(false)

  const fileRef = useRef<HTMLInputElement | null>(null)
  const [uploadFile, setUploadFile] = useState<File | null>(null)
  const [uploadType, setUploadType] = useState('0')
  const [uploading, setUploading] = useState(false)

  const list = useList<AssetItem>(
    `${kw}|${typeFilter}|${auditFilter}`,
    (page, pageSize) =>
      adminApi.assets({
        keyword: kw || undefined,
        asset_type: typeFilter === 'all' ? undefined : Number(typeFilter),
        audit_status: auditFilter === 'all' ? undefined : Number(auditFilter),
        page,
        page_size: pageSize,
      }),
    10,
  )

  const openCreate = () => {
    setFormError('')
    setForm(emptyAsset())
  }

  const openEdit = (a: AssetItem) => {
    setFormError('')
    setForm(assetToForm(a))
  }

  const save = async () => {
    if (!form) return
    if (!form.asset_url.trim()) {
      setFormError(tt(lang, '素材 URL 不能为空（也可用上方上传通道）', 'Asset URL is required (or use the upload panel)'))
      return
    }
    const body: Partial<AssetItem> = {
      asset_type: form.asset_type,
      asset_url: form.asset_url.trim(),
      asset_name: form.asset_name.trim() || null,
      name_zh: form.name_zh.trim() || null,
      name_en: form.name_en.trim() || null,
      desc_zh: form.desc_zh,
      desc_en: form.desc_en,
      subtitle_zh_url: form.subtitle_zh_url.trim() || null,
      subtitle_en_url: form.subtitle_en_url.trim() || null,
      copyright_desc: form.copyright_desc,
    }
    setSaving(true)
    setFormError('')
    try {
      if (form.id === null) {
        await adminApi.createAsset(body)
        setNotice(tt(lang, '素材已创建（待审核）', 'Asset created (pending review)'))
      } else {
        await adminApi.updateAsset(form.id, body)
        setNotice(tt(lang, '素材已保存', 'Asset saved'))
      }
      setForm(null)
      list.reload(form.id === null ? 1 : undefined)
    } catch (e) {
      setFormError(errText(e, lang))
    } finally {
      setSaving(false)
    }
  }

  const doUpload = async () => {
    if (!uploadFile) {
      setError(tt(lang, '请先选择要上传的本地文件', 'Please choose a local file first'))
      return
    }
    setUploading(true)
    setError('')
    try {
      const base64 = await readBase64(uploadFile)
      const picked = Number(uploadType)
      await adminApi.upload({
        filename: uploadFile.name,
        content_base64: base64,
        asset_type: picked > 0 ? picked : guessType(uploadFile, 1),
        asset_name: uploadFile.name,
      })
      setNotice(
        tt(
          lang,
          '上传成功，素材已进入待审核列表（标题/版权请编辑补充）',
          'Uploaded successfully. The asset is pending review — please fill in the title and copyright.',
        ),
      )
      setUploadFile(null)
      if (fileRef.current) fileRef.current.value = ''
      list.reload(1)
    } catch (e) {
      setError(errText(e, lang))
    } finally {
      setUploading(false)
    }
  }

  const audit = async (a: AssetItem, status: number) => {
    setError('')
    try {
      await adminApi.auditAsset(a.id, status)
      setNotice(
        status === 1
          ? tt(lang, '素材已审核通过', 'Asset approved')
          : tt(lang, '素材已驳回', 'Asset rejected'),
      )
      list.reload()
    } catch (e) {
      setError(errText(e, lang))
    }
  }

  const doDelete = async () => {
    if (!pendingDelete) return
    setDeleting(true)
    try {
      await adminApi.deleteAsset(pendingDelete.id)
      setNotice(tt(lang, '素材已删除', 'Asset deleted'))
      setPendingDelete(null)
      list.reload()
    } catch (e) {
      setError(errText(e, lang))
      setPendingDelete(null)
    } finally {
      setDeleting(false)
    }
  }

  const thumb = (a: AssetItem) => {
    if (a.asset_type === 1 && a.asset_url) {
      return (
        <img
          className="asset-thumb"
          src={a.asset_url}
          alt={a.name_zh || a.asset_name || ''}
          loading="lazy"
          onError={(e) => {
            e.currentTarget.style.visibility = 'hidden'
          }}
        />
      )
    }
    return (
      <span className="asset-thumb placeholder">{a.asset_type === 2 ? '🎵' : a.asset_type === 3 ? '🎬' : '📄'}</span>
    )
  }

  return (
    <div>
      <h3 className="admin-page-title">{tt(lang, '素材资源库', 'Asset library')}</h3>
      <p className="admin-page-desc">
        {tt(
          lang,
          '图片 / 音频 / 视频素材统一管理：支持本地上传（base64 通道）或手工填写 URL，维护中英标题说明、版权与双语字幕。',
          'Manage images, audio and video assets: upload local files (base64 channel) or paste a URL, maintain bilingual titles, copyright and subtitles.',
        )}
      </p>

      {error && <TipBar kind="error" text={error} onClose={() => setError('')} />}
      {notice && <TipBar kind="ok" text={notice} onClose={() => setNotice('')} />}
      {list.error ? (
        <TipBar kind="error" text={errText(list.error, lang)} onClose={() => list.setError(null)} />
      ) : null}

      <div className="admin-card-block">
        <h3>{tt(lang, '上传本地素材', 'Upload a local asset')}</h3>
        <div className="admin-inline">
          <input
            ref={fileRef}
            className="admin-input"
            style={{ maxWidth: 340 }}
            type="file"
            accept="image/*,audio/*,video/*"
            onChange={(e) => setUploadFile(e.target.files && e.target.files[0] ? e.target.files[0] : null)}
          />
          <select className="admin-select" style={{ width: 160 }} value={uploadType} onChange={(e) => setUploadType(e.target.value)}>
            <option value="0">{tt(lang, '按文件类型自动判断', 'Auto by file type')}</option>
            <option value="1">{assetTypeLabel(1, lang)}</option>
            <option value="2">{assetTypeLabel(2, lang)}</option>
            <option value="3">{assetTypeLabel(3, lang)}</option>
          </select>
          <button className="admin-btn primary" type="button" onClick={() => void doUpload()} disabled={uploading}>
            {uploading ? tt(lang, '上传中…', 'Uploading…') : tt(lang, '上传', 'Upload')}
          </button>
          {uploadFile && (
            <span className="admin-hint" style={{ margin: 0 }}>
              {uploadFile.name} · {formatSize(uploadFile.size)}
            </span>
          )}
        </div>
        <p className="admin-hint">
          {tt(
            lang,
            '文件将以 base64 方式提交（适合中小体积素材）；大视频建议先上传到静态目录后手工填写 URL。',
            'Files are submitted as base64 (suitable for small/medium assets). For large videos, upload to the static folder and paste the URL instead.',
          )}
        </p>
      </div>

      <div className="admin-toolbar">
        <input
          className="admin-input grow"
          type="text"
          value={kwInput}
          placeholder={tt(lang, '搜索素材标题 / 文件名', 'Search title or file name')}
          onChange={(e) => setKwInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') setKw(kwInput.trim())
          }}
        />
        <select className="admin-select" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
          <option value="all">{tt(lang, '全部类型', 'All types')}</option>
          <option value="1">{assetTypeLabel(1, lang)}</option>
          <option value="2">{assetTypeLabel(2, lang)}</option>
          <option value="3">{assetTypeLabel(3, lang)}</option>
        </select>
        <select className="admin-select" value={auditFilter} onChange={(e) => setAuditFilter(e.target.value)}>
          <option value="all">{tt(lang, '全部审核状态', 'All audit states')}</option>
          <option value="0">{tt(lang, '待审核', 'Pending')}</option>
          <option value="1">{tt(lang, '已通过', 'Approved')}</option>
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
            setTypeFilter('all')
            setAuditFilter('all')
          }}
        >
          {tt(lang, '重置', 'Reset')}
        </button>
        <button className="admin-btn primary" type="button" onClick={openCreate}>
          + {tt(lang, '手工新增', 'Add by URL')}
        </button>
      </div>

      {list.loading ? (
        <Loading lang={lang} />
      ) : list.list.length === 0 ? (
        <Empty lang={lang} text={tt(lang, '暂无素材数据', 'No assets yet')} />
      ) : (
        <>
          <div className="admin-table-wrap">
            <table className="admin-table">
              <thead>
                <tr>
                  <th className="nowrap">ID</th>
                  <th className="nowrap">{tt(lang, '预览', 'Preview')}</th>
                  <th className="nowrap">{tt(lang, '类型', 'Type')}</th>
                  <th>{tt(lang, '标题 / 地址', 'Title / URL')}</th>
                  <th>{tt(lang, '版权 / 字幕', 'Copyright / Subtitles')}</th>
                  <th className="nowrap">{tt(lang, '大小', 'Size')}</th>
                  <th className="nowrap">{tt(lang, '审核', 'Audit')}</th>
                  <th className="nowrap">{tt(lang, '操作', 'Actions')}</th>
                </tr>
              </thead>
              <tbody>
                {list.list.map((a) => (
                  <tr key={a.id}>
                    <td className="nowrap">{a.id}</td>
                    <td className="nowrap">{thumb(a)}</td>
                    <td className="nowrap">{assetTypeLabel(a.asset_type, lang)}</td>
                    <td>
                      <span className="admin-cell-strong">{a.name_zh || a.asset_name || '—'}</span>
                      <span className="admin-cell-sub">{a.name_en || '—'}</span>
                      <a
                        className="admin-cell-sub"
                        href={a.asset_url}
                        target="_blank"
                        rel="noreferrer"
                        title={a.asset_url}
                      >
                        {a.asset_url.length > 60 ? `${a.asset_url.slice(0, 60)}…` : a.asset_url}
                      </a>
                      <span className="admin-cell-sub">{fmtTime(a.created_at)}</span>
                    </td>
                    <td>
                      <span>{a.copyright_desc || '—'}</span>
                      <span className="admin-cell-sub">
                        {a.subtitle_zh_url ? 'VTT-ZH ✓' : 'VTT-ZH —'} · {a.subtitle_en_url ? 'VTT-EN ✓' : 'VTT-EN —'}
                      </span>
                    </td>
                    <td className="nowrap">{formatSize(a.file_size)}</td>
                    <td className="nowrap">
                      <AuditBadge value={a.audit_status} lang={lang} />
                    </td>
                    <td className="nowrap">
                      <div className="admin-btn-row">
                        <button className="admin-btn sm" type="button" onClick={() => openEdit(a)}>
                          {tt(lang, '编辑', 'Edit')}
                        </button>
                        <button
                          className="admin-btn sm ghost"
                          type="button"
                          disabled={a.audit_status === 1}
                          onClick={() => void audit(a, 1)}
                        >
                          {tt(lang, '通过', 'Approve')}
                        </button>
                        <button
                          className="admin-btn sm ghost"
                          type="button"
                          disabled={a.audit_status === 2}
                          onClick={() => void audit(a, 2)}
                        >
                          {tt(lang, '驳回', 'Reject')}
                        </button>
                        <button className="admin-btn sm danger" type="button" onClick={() => setPendingDelete(a)}>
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
              ? tt(lang, '手工新增素材', 'Add asset by URL')
              : `${tt(lang, '编辑素材', 'Edit asset')} #${form.id}`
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
          <div className="admin-form">
            <FormRow label={tt(lang, '素材类型', 'Asset type')}>
              <select
                className="admin-select"
                value={form.asset_type}
                onChange={(e) => setForm({ ...form, asset_type: Number(e.target.value) })}
              >
                <option value={1}>{assetTypeLabel(1, lang)}</option>
                <option value={2}>{assetTypeLabel(2, lang)}</option>
                <option value={3}>{assetTypeLabel(3, lang)}</option>
              </select>
            </FormRow>
            <FormRow label={tt(lang, '素材 URL', 'Asset URL')}>
              <input
                type="text"
                value={form.asset_url}
                placeholder="/static/assets/xxx.jpg 或 https://…"
                onChange={(e) => setForm({ ...form, asset_url: e.target.value })}
              />
            </FormRow>
            <FormRow label={tt(lang, '文件名', 'File name')}>
              <input
                type="text"
                value={form.asset_name}
                onChange={(e) => setForm({ ...form, asset_name: e.target.value })}
              />
            </FormRow>
            <FormRow label={tt(lang, '中文标题', 'Title (zh)')}>
              <input
                type="text"
                value={form.name_zh}
                onChange={(e) => setForm({ ...form, name_zh: e.target.value })}
              />
            </FormRow>
            <FormRow label={tt(lang, '英文标题', 'Title (en)')}>
              <input
                type="text"
                value={form.name_en}
                onChange={(e) => setForm({ ...form, name_en: e.target.value })}
              />
            </FormRow>
            <FormRow label={tt(lang, '中文说明', 'Description (zh)')}>
              <textarea value={form.desc_zh} onChange={(e) => setForm({ ...form, desc_zh: e.target.value })} />
            </FormRow>
            <FormRow label={tt(lang, '英文说明', 'Description (en)')}>
              <textarea value={form.desc_en} onChange={(e) => setForm({ ...form, desc_en: e.target.value })} />
            </FormRow>
            <FormRow label={tt(lang, '版权说明', 'Copyright')}>
              <textarea
                value={form.copyright_desc}
                placeholder={tt(lang, '来源 / 授权方式 / 使用范围', 'Source / license / usage scope')}
                onChange={(e) => setForm({ ...form, copyright_desc: e.target.value })}
              />
            </FormRow>
            <FormRow label={tt(lang, '中文字幕 URL', 'Subtitle zh (.vtt)')}>
              <input
                type="text"
                value={form.subtitle_zh_url}
                placeholder="/static/subtitles/xxx.zh.vtt"
                onChange={(e) => setForm({ ...form, subtitle_zh_url: e.target.value })}
              />
            </FormRow>
            <FormRow label={tt(lang, '英文字幕 URL', 'Subtitle en (.vtt)')}>
              <input
                type="text"
                value={form.subtitle_en_url}
                placeholder="/static/subtitles/xxx.en.vtt"
                onChange={(e) => setForm({ ...form, subtitle_en_url: e.target.value })}
              />
            </FormRow>
          </div>
        </Modal>
      )}

      {pendingDelete && (
        <Confirm
          lang={lang}
          busy={deleting}
          text={tt(
            lang,
            `确认删除素材 #${pendingDelete.id}「${pendingDelete.name_zh || pendingDelete.asset_name || ''}」？删除为逻辑删除。`,
            `Delete asset #${pendingDelete.id} "${pendingDelete.name_en || pendingDelete.asset_name || ''}"? This is a soft delete.`,
          )}
          onOk={() => void doDelete()}
          onCancel={() => setPendingDelete(null)}
        />
      )}
    </div>
  )
}
