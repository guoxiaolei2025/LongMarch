// A01 管理员登录页（同一入口服务普通研学者注册 / 登录）
import { useState, type FormEvent } from 'react'
import { ApiError, login, register, setStoredUser, setToken } from '../api'
import type { AuthUser } from '../types'
import { errText, tt, type Lang } from './admin/common'
import '../admin.css'

type Mode = 'login' | 'register'

/** 表单内错误提示：按状态码给出可读文案（api.ts 在非 2xx 时会丢掉后端 detail） */
function describeError(e: unknown, mode: Mode, lang: Lang): string {
  if (e instanceof ApiError) {
    if (e.status === 401 && mode === 'login') {
      return tt(lang, '账号或密码错误，请重新输入', 'Incorrect username or password')
    }
    if (e.status === 403) {
      return tt(
        lang,
        '账号已停用，请联系管理员',
        'This account is disabled. Please contact the administrator.',
      )
    }
    if (e.status === 409) {
      return mode === 'register'
        ? tt(lang, '该账号已被注册，请更换账号名或直接登录', 'This username is taken. Pick another one or sign in.')
        : tt(lang, '数据冲突，请稍后重试', 'Conflict, please retry later.')
    }
  }
  return errText(e, lang)
}

export default function AuthPanel(props: {
  lang: 'zh-CN' | 'en-US'
  onClose: () => void
  onSuccess: (user: AuthUser) => void
}) {
  const { lang, onClose, onSuccess } = props
  const [mode, setMode] = useState<Mode>('login')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [nickname, setNickname] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const switchMode = (next: Mode) => {
    setMode(next)
    setError('')
    setPassword('')
    setConfirm('')
  }

  /** 前端预校验，返回错误文案（空串表示通过） */
  const validate = (): string => {
    const name = username.trim()
    if (!name) return tt(lang, '请输入账号', 'Please enter your username')
    if (mode === 'register') {
      if (name.length < 3) return tt(lang, '账号至少 3 个字符', 'Username must be at least 3 characters')
      if (password.length < 6) return tt(lang, '密码至少 6 位', 'Password must be at least 6 characters')
      if (password !== confirm) return tt(lang, '两次输入的密码不一致', 'The two passwords do not match')
    } else if (!password) {
      return tt(lang, '请输入密码', 'Please enter your password')
    }
    return ''
  }

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (busy) return
    const invalid = validate()
    if (invalid) {
      setError(invalid)
      return
    }
    setBusy(true)
    setError('')
    const name = username.trim()
    try {
      const res =
        mode === 'login'
          ? await login(name, password)
          : await register(name, password, nickname.trim() || undefined)
      setToken(res.token)
      setStoredUser(res.user)
      onSuccess(res.user)
    } catch (err) {
      setError(describeError(err, mode, lang))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="auth-mask" onClick={onClose}>
      <div className="auth-panel" onClick={(e) => e.stopPropagation()}>
        <button
          className="auth-close"
          type="button"
          onClick={onClose}
          aria-label={tt(lang, '关闭', 'Close')}
        >
          ×
        </button>

        <h2 className="auth-title">
          {mode === 'login'
            ? tt(lang, '账号登录', 'Sign in')
            : tt(lang, '研学学习者注册', 'Learner sign-up')}
        </h2>
        <p className="auth-sub">
          {tt(
            lang,
            '红军长征足迹数字展系统 · 管理员 / 讲师 / 研学学习者统一入口',
            'Long March Footprints Digital Exhibition · unified entry for admins, instructors and learners',
          )}
        </p>

        <div className="auth-tabs" role="tablist">
          <button
            className={`auth-tab${mode === 'login' ? ' active' : ''}`}
            type="button"
            role="tab"
            aria-selected={mode === 'login'}
            onClick={() => switchMode('login')}
          >
            {tt(lang, '登录', 'Sign in')}
          </button>
          <button
            className={`auth-tab${mode === 'register' ? ' active' : ''}`}
            type="button"
            role="tab"
            aria-selected={mode === 'register'}
            onClick={() => switchMode('register')}
          >
            {tt(lang, '注册', 'Sign up')}
          </button>
        </div>

        <form className="auth-form" onSubmit={onSubmit} noValidate>
          {error && (
            <div className="admin-tip error" role="alert">
              <span>{error}</span>
              <button className="admin-tip-x" type="button" onClick={() => setError('')} aria-label="close">
                ×
              </button>
            </div>
          )}

          <label className="auth-field">
            <span>{tt(lang, '账号', 'Username')}</span>
            <input
              type="text"
              value={username}
              autoComplete="username"
              autoFocus
              placeholder={tt(lang, '请输入账号（至少 3 位）', 'At least 3 characters')}
              onChange={(e) => setUsername(e.target.value)}
            />
          </label>

          <label className="auth-field">
            <span>{tt(lang, '密码', 'Password')}</span>
            <input
              type="password"
              value={password}
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
              placeholder={tt(lang, '请输入密码（至少 6 位）', 'At least 6 characters')}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>

          {mode === 'register' && (
            <>
              <label className="auth-field">
                <span>{tt(lang, '确认密码', 'Confirm password')}</span>
                <input
                  type="password"
                  value={confirm}
                  autoComplete="new-password"
                  onChange={(e) => setConfirm(e.target.value)}
                />
              </label>
              <label className="auth-field">
                <span>{tt(lang, '昵称', 'Nickname')}</span>
                <input
                  type="text"
                  value={nickname}
                  autoComplete="nickname"
                  placeholder={tt(lang, '选填，默认与账号相同', 'Optional, defaults to username')}
                  onChange={(e) => setNickname(e.target.value)}
                />
              </label>
              <p className="auth-hint">
                {tt(
                  lang,
                  '自助注册的账号固定为「研学学习者」角色；管理员与讲师账号请由后台创建。',
                  'Self-registered accounts always get the Learner role. Admin and instructor accounts must be created in the console.',
                )}
              </p>
            </>
          )}

          <button className="auth-submit" type="submit" disabled={busy}>
            {busy
              ? tt(lang, '提交中…', 'Submitting…')
              : mode === 'login'
                ? tt(lang, '登录', 'Sign in')
                : tt(lang, '注册并登录', 'Sign up & sign in')}
          </button>

          <p className="auth-foot">
            {tt(
              lang,
              '账号被停用或忘记密码，请联系系统管理员重置。',
              'If your account is disabled or you forgot the password, please contact the administrator.',
            )}
          </p>
        </form>
      </div>
    </div>
  )
}
