/**
 * 跨组件共用的枚举 → 双语文案映射。
 *
 * 背景：后端 `/api/auth/*` 返回的 `role_name` 固定为中文（`ROLE_NAMES`），
 * 直接渲染会导致英文界面里混入中文；因此展示层统一改用本模块的 `roleLabel(role, lang)`，
 * 只依赖后端返回的数值 `role`（这是语言无关的）。
 */

export type Lang = 'zh-CN' | 'en-US'

/** 角色编号 → 中英双语文案（与后端 app/core/security.py 的 ROLE_* 保持一致） */
export const ROLE_LABELS: Record<number, { zh: string; en: string }> = {
  1: { zh: '管理员', en: 'Administrator' },
  2: { zh: '讲师', en: 'Instructor' },
  3: { zh: '研学学习者', en: 'Learner' },
}

/** 角色文案：未知编号回退为 `#<role>`，便于排查数据问题 */
export function roleLabel(role: number, lang: Lang): string {
  const item = ROLE_LABELS[role]
  if (!item) return `#${role}`
  return lang === 'zh-CN' ? item.zh : item.en
}
