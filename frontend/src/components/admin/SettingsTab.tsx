// A09 系统设置：站点配置键值表批量保存 + 管理员/讲师/学习者账号管理
import { useCallback, useEffect, useMemo, useState } from 'react'
import { adminApi } from '../../api'
import type { AuthUser, ConfigItem } from '../../types'
import {
  Confirm,
  Empty,
  EnableBadge,
  FormRow,
  Loading,
  Modal,
  Pager,
  TipBar,
  errText,
  fmtTime,
  roleLabel,
  tt,
  useList,
  type Lang,
} from './common'

const RECOMMENDED_KEYS = [
  'site.name.zh',
  'site.name.en',
  'site.footer.zh',
  'site.footer.en',
  'exam.pass_score',
  'exam.certificate.title.zh',
  'exam.certificate.title.en',
]

interface UserForm {
  id: number | null
  username: string
  password: string
  nickname: string
  role: number
  enable: number
}

function emptyUser(): UserForm {
  return { id: null, username: '', password: '', nickname: '', role: 3, enable: 1 }
}

export default function SettingsTab({ lang, user }: { lang: Lang; user: AuthUser }) {
  // ---------------- 系统配置 ----------------
  const [configs, setConfigs] = useState<ConfigItem[]>([])
  const [original, setOriginal] = useState<Record<string, string | null>>({})
  const [configLoading, setConfigLoading] = useState(true)
  const [configSaving, setConfigSaving] = useState(false)
  const [configError, setConfigError] = useState('')
  const [configNotice, setConfigNotice] = useState('')
  const [configKeyword, setConfigKeyword] = useState('')

  const loadConfig = useCallback(async () => {
    setConfigLoading(true)
    setConfigError('')
    try {
      const rows = await adminApi.config()
      setConfigs(rows)
      const map: Record<string, string | null> = {}
      rows.forEach((r) => {
        map[r.cfg_key] = r.cfg_value
      })
      setOriginal(map)
    } catch (e) {
      setConfigs([])
      setConfigError(errText(e, lang))
    } finally {
      setConfigLoading(false)
    }
  }, [lang])

  useEffect(() => {
    void loadConfig()
  }, [loadConfig])

  const dirtyItems = useMemo(
    () => configs.filter((c) => (original[c.cfg_key] ?? null) !== (c.cfg_value ?? null)),
    [configs, original],
  )

  const visibleConfigs = useMemo(() => {
    const kw = configKeyword.trim().toLowerCase()
    if (!kw) return configs
    return configs.filter(
      (c) => c.cfg_key.toLowerCase().includes(kw) || (c.remark || '').toLowerCase().includes(kw),
    )
  }, [configs, configKeyword])

  const saveConfig = async () => {
    if (dirtyItems.length === 0) {
      setConfigNotice(tt(lang, '没有需要保存的改动', 'Nothing to save'))
      return
    }
    setConfigSaving(true)
    setConfigError('')
    try {
      const res = await adminApi.saveConfig(dirtyItems)
      setConfigNotice(
        tt(lang, `已保存 ${res.updated} 项配置`, `Saved ${res.updated} configuration item(s)`),
      )
      await loadConfig()
    } catch (e) {
      setConfigError(errText(e, lang))
    } finally {
      setConfigSaving(false)
    }
  }

  // ---------------- 账号管理 ----------------
  const [kwInput, setKwInput] = useState('')
  const [kw, setKw] = useState('')
  const [roleFilter, setRoleFilter] = useState('all')
  const [userError, setUserError] = useState('')
  const [userNotice, setUserNotice] = useState('')
  const [userForm, setUserForm] = useState<UserForm | null>(null)
  const [userFormError, setUserFormError] = useState('')
  const [userSaving, setUserSaving] = useState(false)
  const [pendingDelete, setPendingDelete] = useState<AuthUser | null>(null)
  const [pendingToggle, setPendingToggle] = useState<AuthUser | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [busyId, setBusyId] = useState<number | null>(null)

  const users = useList<AuthUser>(
    `${kw}|${roleFilter}`,
    (page, pageSize) =>
      adminApi.users({
        keyword: kw || undefined,
        role: roleFilter === 'all' ? undefined : Number(roleFilter),
        page,
        page_size: pageSize,
      }),
    10,
  )

  const openCreateUser = () => {
    setUserFormError('')
    setUserForm(emptyUser())
  }

  const openEditUser = (u: AuthUser) => {
    setUserFormError('')
    setUserForm({
      id: u.id,
      username: u.username,
      password: '',
      nickname: u.nickname ?? '',
      role: u.role,
      enable: u.enable,
    })
  }

  const saveUser = async () => {
    if (!userForm) return
    if (userForm.id === null) {
      const name = userForm.username.trim()
      if (name.length < 3) {
        setUserFormError(tt(lang, '账号至少 3 个字符', 'Username must be at least 3 characters'))
        return
      }
      if (userForm.password.length < 6) {
        setUserFormError(tt(lang, '密码至少 6 位', 'Password must be at least 6 characters'))
        return
      }
      setUserSaving(true)
      setUserFormError('')
      try {
        await adminApi.createUser({
          username: name,
          password: userForm.password,
          nickname: userForm.nickname.trim() || undefined,
          role: userForm.role,
        })
        setUserNotice(tt(lang, '账号已创建', 'Account created'))
        setUserForm(null)
        users.reload(1)
      } catch (e) {
        setUserFormError(errText(e, lang))
      } finally {
        setUserSaving(false)
      }
      return
    }

    if (userForm.password && userForm.password.length < 6) {
      setUserFormError(tt(lang, '重置密码至少 6 位', 'The new password must be at least 6 characters'))
      return
    }
    setUserSaving(true)
    setUserFormError('')
    try {
      await adminApi.updateUser(userForm.id, {
        nickname: userForm.nickname.trim(),
        role: userForm.role,
        enable: userForm.enable,
        password: userForm.password ? userForm.password : undefined,
      })
      setUserNotice(tt(lang, '账号已更新', 'Account updated'))
      setUserForm(null)
      users.reload()
    } catch (e) {
      setUserFormError(errText(e, lang))
    } finally {
      setUserSaving(false)
    }
  }

  const toggleEnable = async () => {
    const u = pendingToggle
    if (!u) return
    setBusyId(u.id)
    setUserError('')
    try {
      await adminApi.updateUser(u.id, { enable: u.enable === 1 ? 0 : 1 })
      setUserNotice(
        u.enable === 1 ? tt(lang, '账号已停用', 'Account disabled') : tt(lang, '账号已启用', 'Account enabled'),
      )
      setPendingToggle(null)
      users.reload()
    } catch (e) {
      setUserError(errText(e, lang))
      setPendingToggle(null)
    } finally {
      setBusyId(null)
    }
  }

  const doDeleteUser = async () => {
    if (!pendingDelete) return
    setDeleting(true)
    try {
      await adminApi.deleteUser(pendingDelete.id)
      setUserNotice(tt(lang, '账号已删除', 'Account deleted'))
      setPendingDelete(null)
      users.reload()
    } catch (e) {
      setUserError(errText(e, lang))
      setPendingDelete(null)
    } finally {
      setDeleting(false)
    }
  }

  return (
    <div>
      <h3 className="admin-page-title">{tt(lang, '系统设置', 'System settings')}</h3>
      <p className="admin-page-desc">
        {tt(
          lang,
          '维护站点多语言文本、闯关通过与证书标题等配置，并管理管理员 / 讲师 / 学习者账号与权限。',
          'Maintain bilingual site texts, pass score and certificate titles, and manage administrator, instructor and learner accounts.',
        )}
      </p>

      {/* ---------------- 站点配置 ---------------- */}
      <div className="admin-card-block">
        <h3>{tt(lang, '站点配置', 'Site configuration')}</h3>
        {configError && <TipBar kind="error" text={configError} onClose={() => setConfigError('')} />}
        {configNotice && <TipBar kind="ok" text={configNotice} onClose={() => setConfigNotice('')} />}

        <div className="admin-toolbar">
          <input
            className="admin-input grow"
            type="text"
            value={configKeyword}
            placeholder={tt(lang, '按配置键 / 备注筛选', 'Filter by key or remark')}
            onChange={(e) => setConfigKeyword(e.target.value)}
          />
          <button className="admin-btn ghost" type="button" onClick={() => void loadConfig()} disabled={configLoading}>
            {tt(lang, '重新加载', 'Reload')}
          </button>
          <button
            className="admin-btn primary"
            type="button"
            onClick={() => void saveConfig()}
            disabled={configSaving || dirtyItems.length === 0}
          >
            {configSaving
              ? tt(lang, '保存中…', 'Saving…')
              : `${tt(lang, '批量保存', 'Save changes')}（${dirtyItems.length}）`}
          </button>
        </div>

        <p className="admin-hint">
          {tt(lang, '常用配置键：', 'Common keys: ')}
          {RECOMMENDED_KEYS.join(' / ')}
        </p>

        {configLoading ? (
          <Loading lang={lang} />
        ) : visibleConfigs.length === 0 ? (
          <Empty lang={lang} text={tt(lang, '暂无配置项', 'No configuration items')} />
        ) : (
          <div className="admin-table-wrap">
            <table className="admin-table">
              <thead>
                <tr>
                  <th className="nowrap">{tt(lang, '配置键', 'Key')}</th>
                  <th>{tt(lang, '配置值', 'Value')}</th>
                  <th>{tt(lang, '备注', 'Remark')}</th>
                </tr>
              </thead>
              <tbody>
                {visibleConfigs.map((c) => {
                  const dirty = (original[c.cfg_key] ?? null) !== (c.cfg_value ?? null)
                  return (
                    <tr key={c.cfg_key}>
                      <td className="nowrap">
                        <span className="admin-cell-strong">{c.cfg_key}</span>
                        {dirty && <span className="admin-cell-sub">{tt(lang, '已修改', 'modified')}</span>}
                      </td>
                      <td>
                        <input
                          className="admin-input"
                          type="text"
                          value={c.cfg_value ?? ''}
                          onChange={(e) =>
                            setConfigs((rows) =>
                              rows.map((r) =>
                                r.cfg_key === c.cfg_key ? { ...r, cfg_value: e.target.value } : r,
                              ),
                            )
                          }
                        />
                      </td>
                      <td>{c.remark || '—'}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* ---------------- 账号管理 ---------------- */}
      <div className="admin-card-block">
        <h3>{tt(lang, '账号与权限', 'Accounts & permissions')}</h3>
        {userError && <TipBar kind="error" text={userError} onClose={() => setUserError('')} />}
        {userNotice && <TipBar kind="ok" text={userNotice} onClose={() => setUserNotice('')} />}
        {users.error ? (
          <TipBar kind="error" text={errText(users.error, lang)} onClose={() => users.setError(null)} />
        ) : null}

        <div className="admin-toolbar">
          <input
            className="admin-input grow"
            type="text"
            value={kwInput}
            placeholder={tt(lang, '搜索账号 / 昵称', 'Search username or nickname')}
            onChange={(e) => setKwInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') setKw(kwInput.trim())
            }}
          />
          <select className="admin-select" value={roleFilter} onChange={(e) => setRoleFilter(e.target.value)}>
            <option value="all">{tt(lang, '全部角色', 'All roles')}</option>
            <option value="1">{roleLabel(1, lang)}</option>
            <option value="2">{roleLabel(2, lang)}</option>
            <option value="3">{roleLabel(3, lang)}</option>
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
              setRoleFilter('all')
            }}
          >
            {tt(lang, '重置', 'Reset')}
          </button>
          <button className="admin-btn primary" type="button" onClick={openCreateUser}>
            + {tt(lang, '新建账号', 'New account')}
          </button>
        </div>

        {users.loading ? (
          <Loading lang={lang} />
        ) : users.list.length === 0 ? (
          <Empty lang={lang} text={tt(lang, '暂无账号数据', 'No accounts')} />
        ) : (
          <>
            <div className="admin-table-wrap">
              <table className="admin-table">
                <thead>
                  <tr>
                    <th className="nowrap">ID</th>
                    <th className="nowrap">{tt(lang, '账号', 'Username')}</th>
                    <th className="nowrap">{tt(lang, '昵称', 'Nickname')}</th>
                    <th className="nowrap">{tt(lang, '角色', 'Role')}</th>
                    <th className="nowrap">{tt(lang, '状态', 'Status')}</th>
                    <th className="nowrap">{tt(lang, '最后登录', 'Last login')}</th>
                    <th className="nowrap">{tt(lang, '操作', 'Actions')}</th>
                  </tr>
                </thead>
                <tbody>
                  {users.list.map((u) => {
                    const isSelf = u.id === user.id
                    return (
                      <tr key={u.id}>
                        <td className="nowrap">{u.id}</td>
                        <td className="nowrap">
                          <span className="admin-cell-strong">{u.username}</span>
                          {isSelf && <span className="admin-cell-sub">{tt(lang, '当前登录', 'current')}</span>}
                        </td>
                        <td>{u.nickname || '—'}</td>
                        <td className="nowrap">{roleLabel(u.role, lang)}</td>
                        <td className="nowrap">
                          <EnableBadge value={u.enable} lang={lang} />
                        </td>
                        <td className="nowrap">{fmtTime(u.last_login_at)}</td>
                        <td className="nowrap">
                          <div className="admin-btn-row">
                            <button className="admin-btn sm" type="button" onClick={() => openEditUser(u)}>
                              {tt(lang, '编辑', 'Edit')}
                            </button>
                            <button
                              className="admin-btn sm ghost"
                              type="button"
                              disabled={busyId === u.id || isSelf}
                              title={
                                isSelf
                                  ? tt(lang, '不能停用当前登录账号', 'You cannot disable your own account')
                                  : undefined
                              }
                              onClick={() => setPendingToggle(u)}
                            >
                              {u.enable === 1 ? tt(lang, '停用', 'Disable') : tt(lang, '启用', 'Enable')}
                            </button>
                            <button
                              className="admin-btn sm danger"
                              type="button"
                              disabled={isSelf}
                              title={
                                isSelf
                                  ? tt(lang, '不能删除当前登录账号', 'You cannot delete your own account')
                                  : undefined
                              }
                              onClick={() => setPendingDelete(u)}
                            >
                              {tt(lang, '删除', 'Delete')}
                            </button>
                          </div>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
            <Pager
              lang={lang}
              page={users.page}
              pageSize={users.pageSize}
              total={users.total}
              onPage={(p) => users.goto(p)}
            />
          </>
        )}
        <p className="admin-hint">
          {tt(
            lang,
            '系统会保留至少一个启用的管理员账号，禁止停用自己的账号（后端同样校验）。',
            'The system always keeps at least one enabled administrator and forbids disabling your own account (enforced by the backend too).',
          )}
        </p>
      </div>

      {userForm && (
        <Modal
          title={
            userForm.id === null
              ? tt(lang, '新建账号', 'New account')
              : `${tt(lang, '编辑账号', 'Edit account')} #${userForm.id}`
          }
          onClose={() => setUserForm(null)}
          footer={
            <>
              <button className="admin-btn ghost" type="button" onClick={() => setUserForm(null)} disabled={userSaving}>
                {tt(lang, '取消', 'Cancel')}
              </button>
              <button className="admin-btn primary" type="button" onClick={() => void saveUser()} disabled={userSaving}>
                {userSaving ? tt(lang, '保存中…', 'Saving…') : tt(lang, '保存', 'Save')}
              </button>
            </>
          }
        >
          {userFormError && <TipBar kind="error" text={userFormError} onClose={() => setUserFormError('')} />}
          <div className="admin-form">
            <FormRow label={tt(lang, '账号', 'Username')}>
              <input
                type="text"
                value={userForm.username}
                disabled={userForm.id !== null}
                onChange={(e) => setUserForm({ ...userForm, username: e.target.value })}
              />
            </FormRow>
            <FormRow
              label={
                userForm.id === null
                  ? tt(lang, '密码', 'Password')
                  : tt(lang, '重置密码', 'Reset password')
              }
            >
              <input
                type="password"
                value={userForm.password}
                autoComplete="new-password"
                placeholder={
                  userForm.id === null
                    ? tt(lang, '至少 6 位', 'At least 6 characters')
                    : tt(lang, '留空表示不修改密码', 'Leave empty to keep the current password')
                }
                onChange={(e) => setUserForm({ ...userForm, password: e.target.value })}
              />
            </FormRow>
            <FormRow label={tt(lang, '昵称', 'Nickname')}>
              <input
                type="text"
                value={userForm.nickname}
                onChange={(e) => setUserForm({ ...userForm, nickname: e.target.value })}
              />
            </FormRow>
            <FormRow label={tt(lang, '角色', 'Role')}>
              <select
                className="admin-select"
                value={userForm.role}
                onChange={(e) => setUserForm({ ...userForm, role: Number(e.target.value) })}
              >
                <option value={1}>{roleLabel(1, lang)}</option>
                <option value={2}>{roleLabel(2, lang)}</option>
                <option value={3}>{roleLabel(3, lang)}</option>
              </select>
            </FormRow>
            {userForm.id !== null && (
              <FormRow label={tt(lang, '启用状态', 'Enabled')}>
                <label className="admin-check">
                  <input
                    type="checkbox"
                    checked={userForm.enable === 1}
                    onChange={(e) => setUserForm({ ...userForm, enable: e.target.checked ? 1 : 0 })}
                  />
                  {tt(lang, '允许该账号登录', 'Allow this account to sign in')}
                </label>
              </FormRow>
            )}
          </div>
        </Modal>
      )}

      {pendingToggle && (
        <Confirm
          lang={lang}
          busy={busyId === pendingToggle.id}
          text={
            pendingToggle.enable === 1
              ? tt(
                  lang,
                  `确认停用账号「${pendingToggle.username}」？停用后该账号将无法登录。`,
                  `Disable account "${pendingToggle.username}"? It will no longer be able to sign in.`,
                )
              : tt(
                  lang,
                  `确认启用账号「${pendingToggle.username}」？`,
                  `Enable account "${pendingToggle.username}"?`,
                )
          }
          onOk={() => void toggleEnable()}
          onCancel={() => setPendingToggle(null)}
        />
      )}

      {pendingDelete && (
        <Confirm
          lang={lang}
          busy={deleting}
          text={tt(
            lang,
            `确认删除账号「${pendingDelete.username}」？删除为逻辑删除，该账号将无法登录。`,
            `Delete account "${pendingDelete.username}"? This is a soft delete and the account will no longer be able to sign in.`,
          )}
          onOk={() => void doDeleteUser()}
          onCancel={() => setPendingDelete(null)}
        />
      )}
    </div>
  )
}
