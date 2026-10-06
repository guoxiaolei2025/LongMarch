// 电子证书（U08）：中英双语证书预览 + 手写 canvas 绘制 1200×850 PNG 下载
// 说明：不使用任何新增 npm 依赖，证书图片完全由 Canvas 2D 绘制。

import { useEffect, useState } from 'react'
import type { JSX } from 'react'
import type { Certificate } from '../types'
import { fmtDate, makeT, pct, type Lang } from './exam/shared'

const FONT_FAMILY = '"Microsoft YaHei", "PingFang SC", sans-serif'
const CANVAS_W = 1200
const CANVAS_H = 850

const RED = '#b3261e'
const DEEP_RED = '#8c1c13'
const GOLD = '#c8952a'
const INK = '#3b2a1e'
const CREAM = '#fdf7ec'

function setFont(ctx: CanvasRenderingContext2D, size: number, bold = false) {
  ctx.font = `${bold ? 'bold ' : ''}${size}px ${FONT_FAMILY}`
}

/** 按字符宽度折行（中英文混排）：拉丁单词不会被从中间截断，中文字符逐字折行 */
function wrapText(ctx: CanvasRenderingContext2D, text: string, maxWidth: number): string[] {
  const atoms = text.match(/[A-Za-z0-9][A-Za-z0-9%.,;:'"()/_-]*\s*|\s|[\s\S]/g) ?? []
  const lines: string[] = []
  let line = ''
  for (const atom of atoms) {
    const next = line + atom
    if (line && ctx.measureText(next).width > maxWidth) {
      lines.push(line.replace(/\s+$/, ''))
      line = /^\s+$/.test(atom) ? '' : atom.replace(/^\s+/, '')
    } else {
      line = next
    }
  }
  if (line.trim()) lines.push(line.replace(/\s+$/, ''))
  return lines
}

function drawCentered(
  ctx: CanvasRenderingContext2D,
  text: string,
  y: number,
  size: number,
  bold: boolean,
  color: string,
) {
  setFont(ctx, size, bold)
  ctx.fillStyle = color
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  ctx.fillText(text, CANVAS_W / 2, y)
}

/** 居中折行段落，返回下一段可用的 y 坐标 */
function drawParagraph(
  ctx: CanvasRenderingContext2D,
  text: string,
  startY: number,
  size: number,
  lineHeight: number,
  maxWidth: number,
  color: string,
): number {
  setFont(ctx, size)
  ctx.fillStyle = color
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  const lines = wrapText(ctx, text, maxWidth)
  lines.forEach((line, i) => ctx.fillText(line, CANVAS_W / 2, startY + i * lineHeight))
  return startY + lines.length * lineHeight
}

function starPath(ctx: CanvasRenderingContext2D, cx: number, cy: number, outer: number, inner: number) {
  ctx.beginPath()
  for (let i = 0; i < 10; i += 1) {
    const r = i % 2 === 0 ? outer : inner
    const angle = (Math.PI / 5) * i - Math.PI / 2
    const x = cx + r * Math.cos(angle)
    const y = cy + r * Math.sin(angle)
    if (i === 0) ctx.moveTo(x, y)
    else ctx.lineTo(x, y)
  }
  ctx.closePath()
}

/** 印章风格圆形装饰（双圈 + 五角星 + 文字） */
function drawSeal(ctx: CanvasRenderingContext2D, cx: number, cy: number, r: number) {
  ctx.save()
  ctx.strokeStyle = RED
  ctx.lineWidth = 5
  ctx.beginPath()
  ctx.arc(cx, cy, r, 0, Math.PI * 2)
  ctx.stroke()
  ctx.lineWidth = 2
  ctx.beginPath()
  ctx.arc(cx, cy, r - 10, 0, Math.PI * 2)
  ctx.stroke()

  ctx.fillStyle = RED
  starPath(ctx, cx, cy - r * 0.5, r * 0.2, r * 0.085)
  ctx.fill()

  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  setFont(ctx, 20, true)
  ctx.fillText('红军长征', cx, cy + r * 0.06)
  setFont(ctx, 17, true)
  ctx.fillText('研学证书', cx, cy + r * 0.42)
  setFont(ctx, 9)
  ctx.fillText('LONG MARCH', cx, cy + r * 0.76)
  ctx.restore()
}

/** 四角金色角饰 */
function drawCorners(ctx: CanvasRenderingContext2D) {
  const inset = 62
  const len = 46
  const corners: [number, number, number, number][] = [
    [inset, inset, 1, 1],
    [CANVAS_W - inset, inset, -1, 1],
    [inset, CANVAS_H - inset, 1, -1],
    [CANVAS_W - inset, CANVAS_H - inset, -1, -1],
  ]
  ctx.save()
  ctx.strokeStyle = GOLD
  ctx.lineWidth = 3
  corners.forEach(([x, y, dx, dy]) => {
    ctx.beginPath()
    ctx.moveTo(x + dx * len, y)
    ctx.lineTo(x, y)
    ctx.lineTo(x, y + dy * len)
    ctx.stroke()
  })
  ctx.restore()
}

/** 绘制证书并返回 PNG dataURL */
export function renderCertificatePng(cert: Certificate, lang: Lang): string {
  const canvas = document.createElement('canvas')
  canvas.width = CANVAS_W
  canvas.height = CANVAS_H
  const ctx = canvas.getContext('2d')
  if (!ctx) {
    throw new Error(lang === 'zh-CN' ? '当前浏览器不支持 Canvas 绘图' : 'Canvas is not supported here')
  }

  const t = makeT(lang)
  const name = cert.user_name || t('研学学员', 'Study Participant')
  const accText = pct(cert.accuracy)

  // 底色 + 双层红框
  ctx.fillStyle = CREAM
  ctx.fillRect(0, 0, CANVAS_W, CANVAS_H)
  ctx.strokeStyle = RED
  ctx.lineWidth = 12
  ctx.strokeRect(26, 26, CANVAS_W - 52, CANVAS_H - 52)
  ctx.lineWidth = 2
  ctx.strokeRect(52, 52, CANVAS_W - 104, CANVAS_H - 104)
  drawCorners(ctx)

  // 标题：lang 决定主副层次，两种语言都出现
  const zhTitle = '红军长征研学电子证书'
  const enTitle = 'Long March Study E-Certificate'
  drawCentered(ctx, lang === 'zh-CN' ? zhTitle : enTitle, 122, lang === 'zh-CN' ? 54 : 44, true, DEEP_RED)
  drawCentered(ctx, lang === 'zh-CN' ? enTitle : zhTitle, 174, lang === 'zh-CN' ? 25 : 30, false, RED)

  ctx.save()
  ctx.strokeStyle = GOLD
  ctx.lineWidth = 2
  ctx.beginPath()
  ctx.moveTo(340, 204)
  ctx.lineTo(860, 204)
  ctx.stroke()
  ctx.restore()

  drawCentered(ctx, t('兹证明 / This is to certify that', 'This is to certify that / 兹证明'), 250, 21, false, '#7a5b3a')

  // 署名
  setFont(ctx, 46, true)
  ctx.fillStyle = '#1a1a1a'
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  ctx.fillText(name, CANVAS_W / 2, 308)
  ctx.save()
  ctx.strokeStyle = 'rgba(179, 38, 30, 0.45)'
  ctx.lineWidth = 2
  ctx.beginPath()
  ctx.moveTo(390, 334)
  ctx.lineTo(810, 334)
  ctx.stroke()
  ctx.restore()

  // 正文（中英双语都绘制）
  const zhBody = `兹证明 ${name} 同学在「红军长征足迹数字展系统」线上答题研学中，累计作答 ${cert.total_questions} 题，得分 ${cert.total_score} 分，正确率 ${accText}，通关 ${cert.levels_passed} 个研学关卡，特发此证，以资鼓励。`
  const enBody = `This certifies that ${name} completed ${cert.total_questions} question(s) with a score of ${cert.total_score} (accuracy ${accText}) and passed ${cert.levels_passed} study level(s) in the Long March Digital Exhibition online quiz programme.`

  if (lang === 'zh-CN') {
    let y = drawParagraph(ctx, zhBody, 382, 21, 31, 1000, INK)
    y += 34
    drawParagraph(ctx, enBody, y, 17, 26, 1000, '#7a5b3a')
  } else {
    let y = drawParagraph(ctx, enBody, 382, 20, 30, 1000, INK)
    y += 32
    drawParagraph(ctx, zhBody, y, 18, 28, 1000, '#7a5b3a')
  }

  // 数据栏
  const stats: { label: string; value: string }[] = [
    { label: t('得分 / Score', 'Score / 得分'), value: String(cert.total_score) },
    { label: t('题数 / Questions', 'Questions / 题数'), value: String(cert.total_questions) },
    { label: t('正确率 / Accuracy', 'Accuracy / 正确率'), value: accText },
    { label: t('通关关卡 / Levels', 'Levels / 通关关卡'), value: String(cert.levels_passed) },
  ]
  stats.forEach((item, i) => {
    const cx = 255 + i * 230
    setFont(ctx, 32, true)
    ctx.fillStyle = DEEP_RED
    ctx.textAlign = 'center'
    ctx.textBaseline = 'middle'
    ctx.fillText(item.value, cx, 552)
    setFont(ctx, 15)
    ctx.fillStyle = '#7a5b3a'
    ctx.fillText(item.label, cx, 586)
  })

  // 证书编号 / 签发日期
  setFont(ctx, 19)
  ctx.fillStyle = INK
  ctx.textBaseline = 'middle'
  ctx.textAlign = 'left'
  ctx.fillText(`证书编号 / Cert No.：${cert.cert_no}`, 110, 616)
  ctx.textAlign = 'right'
  ctx.fillText(`签发日期 / Issued：${fmtDate(cert.issued_at)}`, 1090, 616)

  // 落款 + 印章
  setFont(ctx, 24, true)
  ctx.fillStyle = DEEP_RED
  ctx.textAlign = 'left'
  ctx.textBaseline = 'middle'
  ctx.fillText('红军长征足迹数字展系统', 110, 700)
  setFont(ctx, 16)
  ctx.fillStyle = '#7a5b3a'
  ctx.fillText('Long March Digital Exhibition', 110, 730)
  drawSeal(ctx, 955, 710, 70)

  return canvas.toDataURL('image/png')
}

export default function CertificateView(props: {
  certificate: Certificate
  lang: 'zh-CN' | 'en-US'
  onClose: () => void
}): JSX.Element {
  const { certificate, lang, onClose } = props
  const t = makeT(lang)
  const [dataUrl, setDataUrl] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)

  useEffect(() => {
    try {
      setDataUrl(renderCertificatePng(certificate, lang))
      setError(null)
    } catch (e) {
      setDataUrl(null)
      setError(e instanceof Error ? e.message : String(e))
    }
  }, [certificate, lang])

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  function download() {
    if (!dataUrl) return
    const safeNo = (certificate.cert_no || String(certificate.id)).replace(/[^A-Za-z0-9._-]/g, '-')
    const a = document.createElement('a')
    a.href = dataUrl
    a.download = `long-march-certificate-${safeNo}.png`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    setSaved(true)
  }

  const meta: { label: string; value: string }[] = [
    { label: t('署名', 'Name'), value: certificate.user_name || t('未署名', 'Unsigned') },
    { label: t('证书编号', 'Cert No.'), value: certificate.cert_no },
    { label: t('得分', 'Score'), value: String(certificate.total_score) },
    { label: t('题数', 'Questions'), value: String(certificate.total_questions) },
    { label: t('正确率', 'Accuracy'), value: pct(certificate.accuracy) },
    { label: t('通关关卡数', 'Levels passed'), value: String(certificate.levels_passed) },
    { label: t('签发日期', 'Issued at'), value: fmtDate(certificate.issued_at) },
  ]

  return (
    <div className="cert-shell" onClick={props.onClose}>
      <div className="cert-card" onClick={(e) => e.stopPropagation()}>
        <div className="cert-head">
          <div>
            <h2>{t('研学电子证书', 'Study E-Certificate')}</h2>
            <div className="cert-head-sub">
              {certificate.cert_no} · {t('长按图片可保存', 'Long-press the image to save')}
            </div>
          </div>
          <button type="button" className="exam-close" onClick={props.onClose}>
            {t('关闭', 'Close')}
          </button>
        </div>

        {error ? <div className="exam-tip bad">{t('证书图片生成失败：', 'Failed to render certificate: ')}{error}</div> : null}

        {dataUrl ? (
          <div className="cert-frame">
            <img className="cert-img" src={dataUrl} alt={t('红军长征研学电子证书', 'Long March Study E-Certificate')} />
          </div>
        ) : (
          // Canvas 不可用时的 DOM 回退版本（纯 CSS/SVG 装饰）
          <div className="cert-dom">
            <h3>{lang === 'zh-CN' ? '红军长征研学电子证书' : 'Long March Study E-Certificate'}</h3>
            <h4>{lang === 'zh-CN' ? 'Long March Study E-Certificate' : '红军长征研学电子证书'}</h4>
            <div className="cert-dom-name">{certificate.user_name || t('研学学员', 'Study Participant')}</div>
            <div className="cert-dom-line">
              {t(
                `兹证明该学员完成 ${certificate.total_questions} 道题目，得分 ${certificate.total_score} 分，正确率 ${pct(
                  certificate.accuracy,
                )}，通关 ${certificate.levels_passed} 个研学关卡。`,
                `Completed ${certificate.total_questions} questions with a score of ${certificate.total_score}, accuracy ${pct(
                  certificate.accuracy,
                )}, ${certificate.levels_passed} level(s) passed.`,
              )}
            </div>
            <div className="cert-dom-line" style={{ marginTop: 12 }}>
              {t('证书编号', 'Cert No.')}：{certificate.cert_no}
              <br />
              {t('签发日期', 'Issued')}：{fmtDate(certificate.issued_at)}
            </div>
            <div className="cert-dom-seal">
              红军长征
              <br />
              研学证书
            </div>
            <div className="cert-dom-line" style={{ textAlign: 'center', marginTop: 12 }}>
              红军长征足迹数字展系统 / Long March Digital Exhibition
            </div>
          </div>
        )}

        <div className="cert-actions">
          <button type="button" className="exam-btn gold" disabled={!dataUrl} onClick={download}>
            {t('下载证书图片（PNG）', 'Download certificate (PNG)')}
          </button>
          <button type="button" className="exam-btn ghost" onClick={props.onClose}>
            {t('关闭', 'Close')}
          </button>
        </div>
        <div className="exam-tip">
          {saved
            ? t('已开始下载，可在手机相册/下载目录中查看', 'Download started — check your downloads or photo album')
            : t(
                '移动端可长按上方证书图片保存到相册',
                'On mobile, long-press the certificate image above to save it',
              )}
        </div>

        <div className="cert-meta">
          {meta.map((m) => (
            <div key={m.label}>
              <span>{m.label}</span>
              {m.value}
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
