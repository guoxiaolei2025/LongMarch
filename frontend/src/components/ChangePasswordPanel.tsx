import { useEffect, useRef, useState } from 'react'
import { changePassword } from '../api'

/**
 * 修改密码弹层（登录用户自助修改）。
 *
 * - 校验：新密码 ≥6 位、两次输入一致、新旧不同（前端先给即时提示，后端仍会再校验一次）；
 * - 提交：POST /api/auth/change-password，后端校验原密码并返回中文错误原因；
 * - 成功后停留约 1.6s 展示结果再自动关闭，并提示其它设备会话的失效时机。
 *
 * 样式复用登录面板（AuthPanel）的 .auth-* 类，避免重复造一套弹窗皮肤。
 */
export default function ChangePasswordPanel({
  lang,
  username,
  onClose,
}: {
  lang: 'zh-CN' | 'en-US'
  /** 当前账号（仅用于展示） */
  username?: string | null
  onClose: () => void
}) {
  const tt = (zh: string, en: string) => (lang === 'zh-CN' ? zh : en)

  const [oldPassword, setOldPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [error, setError] = useState('')
  const [done, setDone] = useState(false)
  const [busy, setBusy] = useState(false)
  const firstInputRef = useRef<HTMLInputElement | null>(null)

  useEffect(() => {
    // PC 端自动聚焦（移动端不聚焦，避免立刻弹出软键盘）；Esc 关闭
    if (window.matchMedia('(min-width: 769px)').matches) firstInputRef.current?.focus()
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    if (busy) return
    setError('')
    if (!oldPassword) {
      setError(tt('请输入原密码', 'Please enter your current password'))
      return
    }
    if (newPassword.length < 6) {
      setError(tt('新密码至少 6 位', 'New password must be at least 6 characters'))
      return
    }
    if (newPassword === oldPassword) {
      setError(tt('新密码不能与原密码相同', 'The new password must differ from the current one'))
      return
    }
    if (newPassword !== confirmPassword) {
      setError(tt('两次输入的新密码不一致', 'The two new passwords do not match'))
      return
    }
    setBusy(true)
    try {
      await changePassword(oldPassword, newPassword)
      setDone(true)
      // 成功后停留 2.6s 便于阅读提示，再自动关闭
      window.setTimeout(onClose, 2600)
    } catch (err) {
      setError(err instanceof Error ? err.message : tt('修改失败，请稍后重试', 'Failed, please retry later'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="auth-mask" onClick={onClose}>
      <div className="auth-panel pwd-panel" onClick={(e) => e.stopPropagation()}>
        <button className="auth-close" type="button" onClick={onClose} aria-label={tt('关闭', 'Close')}>
          ×
        </button>

        <h2 className="auth-title">{tt('修改密码', 'Change password')}</h2>
        <p className="auth-sub">
          {username
            ? `${tt('当前账号', 'Signed in as')}：${username}`
            : tt('修改当前登录账号的密码', 'Update the password of the signed-in account')}
        </p>

        {done ? (
          <div className="pwd-done" role="status">
            <p className="pwd-done-title">✓ {tt('密码已更新', 'Password updated')}</p>
            <p className="auth-hint">
              {tt(
                '其它设备上已登录的会话在令牌到期前仍然有效；如需立即失效请退出登录后重新登录。',
                'Sessions on other devices stay valid until their token expires.',
              )}
            </p>
          </div>
        ) : (
          <form className="auth-form" onSubmit={submit} noValidate>
            {error && (
              <div className="admin-tip error" role="alert">
                <span>{error}</span>
                <button className="admin-tip-x" type="button" onClick={() => setError('')} aria-label="close">
                  ×
                </button>
              </div>
            )}

            <label className="auth-field">
              <span>{tt('原密码', 'Current password')}</span>
              <input
                ref={firstInputRef}
                type="password"
                autoComplete="current-password"
                value={oldPassword}
                onChange={(e) => setOldPassword(e.target.value)}
              />
            </label>

            <label className="auth-field">
              <span>{tt('新密码（至少 6 位）', 'New password (min 6)')}</span>
              <input
                type="password"
                autoComplete="new-password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
              />
            </label>

            <label className="auth-field">
              <span>{tt('确认新密码', 'Confirm new password')}</span>
              <input
                type="password"
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
              />
            </label>

            <button className="auth-submit" type="submit" disabled={busy}>
              {busy ? tt('提交中…', 'Submitting…') : tt('确认修改', 'Update password')}
            </button>
          </form>
        )}
      </div>
    </div>
  )
}
