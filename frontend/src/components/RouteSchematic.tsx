import { useEffect, useMemo, useState } from 'react'
import type { JSX } from 'react'
import { fetchNodes } from '../api'
import type { MapNode } from '../types'

/**
 * 长征路线示意图（作战示意图的合规替代）。
 *
 * - 取全部系统点位（fetchNodes），按 node_sort 排序后用「等比投影」映射到 SVG viewBox：
 *   scale = min(可用宽 / 经度跨度, 可用高 / 纬度跨度)，经纬度使用同一比例（等比），
 *   因此路线形状不失真；纬度向上取反（北在上），整体居中。
 * - 折线为行军路线，当前战斗节点用红色高亮点 + 名称标注，其余为小圆点。
 * - 明确标注为「依据系统点位自动绘制」，不冒充历史照片。
 */

const VIEW_W = 320
const VIEW_H = 190
const PAD = 20

const TEXT = {
  zh: {
    title: '长征路线示意图（依据系统点位自动绘制）',
    note: '自动示意图：由系统点位的经纬度等比投影绘制，非历史影像资料。',
    loading: '示意图绘制中…',
    error: '示意图暂时无法加载',
    aria: '长征路线示意图',
  },
  en: {
    title: 'Route schematic (auto-drawn from system route nodes)',
    note: 'Auto-generated: equal-scale projection of system node coordinates, not a historical image.',
    loading: 'Drawing schematic…',
    error: 'Schematic is temporarily unavailable',
    aria: 'Long March route schematic',
  },
} as const

interface Projected {
  id: number
  node_type: number
  name: string
  x: number
  y: number
}

function nodeColor(nodeType: number): string {
  if (nodeType === 1) return '#2ecc71' // 起点
  if (nodeType === 3) return '#ffd166' // 终点
  return '#9fb6d3' // 战斗点
}

export default function RouteSchematic({
  node,
  lang,
}: {
  node: MapNode
  lang: 'zh-CN' | 'en-US'
}): JSX.Element {
  const t = lang === 'zh-CN' ? TEXT.zh : TEXT.en
  const [nodes, setNodes] = useState<MapNode[]>([])
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let alive = true
    setLoading(true)
    setFailed(false)
    fetchNodes(lang)
      .then((list) => {
        if (!alive) return
        setNodes(Array.isArray(list) ? list : [])
      })
      .catch(() => {
        if (!alive) return
        setNodes([])
        setFailed(true)
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => {
      alive = false
    }
  }, [lang])

  /** 等比投影：经纬度统一比例，缺失/非法坐标直接跳过 */
  const projected = useMemo<Projected[]>(() => {
    const raw = nodes
      .map((n) => ({
        node: n,
        lon: Number(n.longitude),
        lat: Number(n.latitude),
      }))
      .filter((p) => Number.isFinite(p.lon) && Number.isFinite(p.lat))
      .sort((a, b) => (a.node.node_sort ?? 0) - (b.node.node_sort ?? 0))

    if (raw.length === 0) return []

    const lons = raw.map((p) => p.lon)
    const lats = raw.map((p) => p.lat)
    const minLon = Math.min(...lons)
    const maxLon = Math.max(...lons)
    const minLat = Math.min(...lats)
    const maxLat = Math.max(...lats)
    const spanLon = Math.max(maxLon - minLon, 0.001)
    const spanLat = Math.max(maxLat - minLat, 0.001)
    const scale = Math.min((VIEW_W - PAD * 2) / spanLon, (VIEW_H - PAD * 2) / spanLat)
    const offX = (VIEW_W - spanLon * scale) / 2
    const offY = (VIEW_H - spanLat * scale) / 2

    return raw.map((p) => ({
      id: p.node.id,
      node_type: p.node.node_type,
      name: p.node.name || '',
      x: offX + (p.lon - minLon) * scale,
      // SVG y 轴向下，纬度越高越靠上
      y: VIEW_H - offY - (p.lat - minLat) * scale,
    }))
  }, [nodes])

  const current = useMemo<Projected | null>(() => {
    const hit = projected.find((p) => p.id === node.id)
    if (hit) return hit
    const lon = Number(node.longitude)
    const lat = Number(node.latitude)
    if (!Number.isFinite(lon) || !Number.isFinite(lat)) return null
    // 当前点位不在列表中（理论上不会发生）：退化到已投影点集的粗略位置
    if (projected.length === 0) return null
    return { id: node.id, node_type: node.node_type, name: node.name || '', x: projected[0].x, y: projected[0].y }
  }, [projected, node])

  const polyline = projected.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ')
  const labelX = current ? Math.min(Math.max(current.x, 44), VIEW_W - 44) : 0
  const labelY = current ? (current.y < 26 ? current.y + 18 : current.y - 12) : 0

  return (
    <figure className="lm-schematic">
      <figcaption className="lm-schematic-title">{t.title}</figcaption>

      {loading ? (
        <p className="lm-state">{t.loading}</p>
      ) : failed ? (
        <p className="lm-state">{t.error}</p>
      ) : projected.length === 0 ? (
        <p className="lm-state">{t.error}</p>
      ) : (
        <svg
          className="lm-schematic-svg"
          viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
          role="img"
          aria-label={t.aria}
          preserveAspectRatio="xMidYMid meet"
        >
          <rect x="0" y="0" width={VIEW_W} height={VIEW_H} fill="#08152a" />
          {polyline && (
            <polyline
              points={polyline}
              fill="none"
              stroke="#2e5a8c"
              strokeWidth="1.6"
              strokeLinejoin="round"
              strokeLinecap="round"
            />
          )}
          {projected
            .filter((p) => p.id !== node.id)
            .map((p) => (
              <circle key={p.id} cx={p.x} cy={p.y} r="2.4" fill={nodeColor(p.node_type)} opacity="0.9" />
            ))}
          {current && (
            <>
              <circle cx={current.x} cy={current.y} r="7" fill="rgba(192,57,43,0.25)" />
              <circle cx={current.x} cy={current.y} r="4" fill="#c0392b" stroke="#ffd166" strokeWidth="1.2" />
              <text
                x={labelX}
                y={labelY}
                textAnchor="middle"
                fontSize="9"
                fill="#ffd166"
                style={{ paintOrder: 'stroke', stroke: '#08152a', strokeWidth: '2.5px' }}
              >
                {current.name.slice(0, 16)}
              </text>
            </>
          )}
        </svg>
      )}

      <p className="lm-schematic-note">{t.note}</p>
    </figure>
  )
}
