import { useMemo, useEffect, useState, useRef } from 'react'
import { Canvas, useThree, useFrame } from '@react-three/fiber'
import { Html, OrbitControls, Line } from '@react-three/drei'
import * as THREE from 'three'
import type { MapNode } from '../types'

const CENTER_LON = 109
const CENTER_LAT = 31
const PLATE_TOP = 0.3

/** 窄屏（手机端 ≤768px）判定，与 App.tsx 的响应式断点保持一致 */
function useIsNarrow() {
  const [narrow, setNarrow] = useState(
    () => typeof window !== 'undefined' && window.matchMedia('(max-width: 768px)').matches,
  )
  useEffect(() => {
    const mq = window.matchMedia('(max-width: 768px)')
    const handler = (e: MediaQueryListEvent) => setNarrow(e.matches)
    mq.addEventListener('change', handler)
    return () => mq.removeEventListener('change', handler)
  }, [])
  return narrow
}

// 长征经过的省份（DataV GeoJSON properties.name 字段）
const LONG_MARCH_PROVINCES = new Set([
  '江西省', '湖南省', '贵州省', '云南省', '四川省',
  '甘肃省', '陕西省', '广西壮族自治区',
])

// 省名中英映射
const PROVINCE_EN: Record<string, string> = {
  '北京市': 'Beijing', '天津市': 'Tianjin', '上海市': 'Shanghai', '重庆市': 'Chongqing',
  '河北省': 'Hebei', '山西省': 'Shanxi', '辽宁省': 'Liaoning', '吉林省': 'Jilin',
  '黑龙江省': 'Heilongjiang', '江苏省': 'Jiangsu', '浙江省': 'Zhejiang', '安徽省': 'Anhui',
  '福建省': 'Fujian', '江西省': 'Jiangxi', '山东省': 'Shandong', '河南省': 'Henan',
  '湖北省': 'Hubei', '湖南省': 'Hunan', '广东省': 'Guangdong', '海南省': 'Hainan',
  '四川省': 'Sichuan', '贵州省': 'Guizhou', '云南省': 'Yunnan', '陕西省': 'Shaanxi',
  '甘肃省': 'Gansu', '青海省': 'Qinghai', '台湾省': 'Taiwan',
  '内蒙古自治区': 'Inner Mongolia', '广西壮族自治区': 'Guangxi',
  '西藏自治区': 'Tibet', '宁夏回族自治区': 'Ningxia', '新疆维吾尔自治区': 'Xinjiang',
  '香港特别行政区': 'Hong Kong', '澳门特别行政区': 'Macau',
}

// 长征经过省用暖色调高亮，其他省用蓝紫色系区分
const WARM_COLORS = ['#c0392b', '#d35400', '#e67e22', '#cd6155', '#b03a2e', '#ca6f1e', '#af601a', '#922b21']

function project(lon: number, lat: number): [number, number] {
  return [lon - CENTER_LON, lat - CENTER_LAT]
}

const TYPE_COLOR: Record<number, string> = {
  1: '#2ecc71',
  2: '#ff5252',
  3: '#ffd700',
}

function provinceColor(name: string, index: number): string {
  if (LONG_MARCH_PROVINCES.has(name)) {
    return WARM_COLORS[[...LONG_MARCH_PROVINCES].indexOf(name) % WARM_COLORS.length]
  }
  const hue = 180 + (index * 17) % 90
  const light = 28 + (index % 4) * 6
  return `hsl(${hue}, 45%, ${light}%)`
}

// ---------- 从 GeoJSON 坐标环生成 Shape ----------
function ringsToShapes(coords: number[][][]): THREE.Shape[] {
  const shapes: THREE.Shape[] = []
  coords.forEach((ring) => {
    if (ring.length < 3) return
    const s = new THREE.Shape()
    ring.forEach(([lon, lat], i) => {
      const [x, y] = project(lon, lat)
      if (i === 0) s.moveTo(x, y)
      else s.lineTo(x, y)
    })
    s.closePath()
    shapes.push(s)
  })
  return shapes
}

// ---------- 单个省/区域挤出块 + 省界线 + 省名水印 ----------
function ProvinceMesh({ feature, index, lang }: { feature: any; index: number; lang: string }) {
  const { shapes, outlineRings } = useMemo(() => {
    const geo = feature.geometry
    if (!geo) {
      return { shapes: [], outlineRings: [] as [number, number, number][][] }
    }
    const polys: number[][][][] = geo.type === 'MultiPolygon' ? geo.coordinates : [geo.coordinates]
    const shapes: THREE.Shape[] = []
    // 每个坐标环单独成一条折线：Line2(LineSegmentsGeometry) 不支持用 NaN 断点分段，
    // 旧实现插入 [NaN,NaN,NaN] 分隔符会导致 computeBoundingSphere 半径 NaN 并在控制台刷警告
    const outlineRings: [number, number, number][][] = []
    polys.forEach((poly) => {
      ringsToShapes(poly).forEach((s) => {
        shapes.push(s)
        outlineRings.push(
          s.getPoints(30).map((p) => [p.x, p.y, PLATE_TOP + 0.02] as [number, number, number]),
        )
      })
    })
    return { shapes, outlineRings }
  }, [feature])

  const color = provinceColor(feature.properties?.name, index)
  // 省名标签位置：优先用 DataV center（省会坐标），个别位置冲突的省手动偏移
  const center: [number, number] | null = useMemo(() => {
    const c = feature.properties?.center
    if (Array.isArray(c) && c.length >= 2) {
      let [x, y] = project(c[0], c[1])
      const name = feature.properties?.name
      // 重庆市与四渡赤水/娄山关标签冲突，往右上移
      if (name === '重庆市') { x += 1.2; y += 0.0 }
      return [x, y]
    }
    return null
  }, [feature])

  // 港澳位置极近，手动错开标签；名称去掉"特别行政区"后缀
  const labelOffset: [number, number] = useMemo(() => {
    const n = feature.properties?.name
    if (n === '香港特别行政区') return [2.0, 1.0]
    if (n === '澳门特别行政区') return [-0.5, -1.2]
    return [0, 0]
  }, [feature])
  const rawName = feature.properties?.name || ''
  const displayName = lang === 'en-US'
    ? (PROVINCE_EN[rawName] || rawName)
    : rawName.replace('特别行政区', '')

  return (
    <>
      {shapes.map((shape, i) => {
        const geo = new THREE.ExtrudeGeometry(shape, {
          depth: PLATE_TOP,
          bevelEnabled: true,
          bevelSize: 0.04,
          bevelThickness: 0.04,
          bevelSegments: 1,
        })
        return (
          <mesh key={i} geometry={geo}>
            <meshStandardMaterial color={color} roughness={0.7} metalness={0.2} />
          </mesh>
        )
      })}
      {outlineRings.map((ring, i) => (
        <Line key={`ring-${i}`} points={ring} color="rgba(255,255,255,0.45)" lineWidth={0.8} />
      ))}
      {center && displayName && (
        // 省名为装饰性水印：z-index 压到点位标签之下，避免盖住点位名称/标记
        <Html
          position={[center[0] + labelOffset[0], center[1] + labelOffset[1], PLATE_TOP + 0.05]}
          center
          style={{ pointerEvents: 'none' }}
          zIndexRange={[6, 3]}
        >
          <div className="province-label">{displayName}</div>
        </Html>
      )}
    </>
  )
}

// ---------- 中国板块 ----------
// 省级边界数据三级回退（去掉对外部 CDN 的运行时依赖，公网/内网部署与移动端更稳）：
//   1) /china-provinces.json                本地随包数据（首选，完整 FeatureCollection，含 name/center）
//   2) DataV 远端 areas_v3 GeoJSON          本地缺失时的公网兜底
//   3) /china.json                          仅单个 Polygon geometry 的粗糙轮廓兜底
// 串行 await 尝试，任一级成功即 return：本地命中时不会再请求远端。
function ChinaPlate({ lang }: { lang: string }) {
  const [features, setFeatures] = useState<any[]>([])

  useEffect(() => {
    let cancelled = false

    const load = async () => {
      // 1) 本地完整 FeatureCollection，可直接取 d.features
      try {
        const r = await fetch('/china-provinces.json')
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        const d = await r.json()
        if (Array.isArray(d?.features) && d.features.length > 0) {
          if (!cancelled) setFeatures(d.features)
          return
        }
        throw new Error('empty features')
      } catch {
        /* 本地数据不可用，继续远端兜底 */
      }

      // 2) 远端 DataV GeoJSON
      try {
        const r = await fetch('https://geo.datav.aliyun.com/areas_v3/bound/100000_full.json')
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        const d = await r.json()
        if (Array.isArray(d?.features) && d.features.length > 0) {
          if (!cancelled) setFeatures(d.features)
          return
        }
        throw new Error('empty features')
      } catch {
        /* 远端不可用，走最后兜底 */
      }

      // 3) /china.json 为单个 Polygon geometry，需包装成 feature（保持原有兜底行为）
      try {
        const r = await fetch('/china.json')
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        const g = await r.json()
        if (!cancelled) setFeatures([{ geometry: g, properties: {} }])
      } catch {
        if (!cancelled) setFeatures([])
      }
    }

    load()
    return () => {
      cancelled = true
    }
  }, [])

  return (
    <>
      {features.map((f, i) => (
        <ProvinceMesh key={i} feature={f} index={i} lang={lang} />
      ))}
    </>
  )
}

// ---------- 飞线流光点 ----------
function FlowDot({ curve, speed = 0.25, offset = 0 }: { curve: THREE.QuadraticBezierCurve3; speed?: number; offset?: number }) {
  const ref = useRef<THREE.Mesh>(null)
  useFrame((state) => {
    if (!ref.current) return
    const t = (state.clock.elapsedTime * speed + offset) % 1
    const p = curve.getPoint(t)
    ref.current.position.copy(p)
  })
  return (
    <mesh ref={ref}>
      <sphereGeometry args={[0.12, 12, 12]} />
      <meshBasicMaterial color="#ffeb3b" />
    </mesh>
  )
}

// ---------- 长征飞线（虚线） ----------
function FlightArc({ from, to, index }: { from: MapNode; to: MapNode; index: number }) {
  const { points, curve } = useMemo(() => {
    const [x1, y1] = project(Number(from.longitude), Number(from.latitude))
    const [x2, y2] = project(Number(to.longitude), Number(to.latitude))
    const midX = (x1 + x2) / 2
    const midY = (y1 + y2) / 2
    const dist = Math.hypot(x2 - x1, y2 - y1)
    const midZ = PLATE_TOP + Math.min(2.5, dist * 0.25)
    const c = new THREE.QuadraticBezierCurve3(
      new THREE.Vector3(x1, y1, PLATE_TOP + 0.05),
      new THREE.Vector3(midX, midY, midZ),
      new THREE.Vector3(x2, y2, PLATE_TOP + 0.05),
    )
    const pts = c.getPoints(60).map((v) => [v.x, v.y, v.z] as [number, number, number])
    return { points: pts, curve: c }
  }, [from, to])

  return (
    <>
      <Line points={points} color="#ff5252" lineWidth={1.5} transparent opacity={0.9} />
      <FlowDot curve={curve} offset={index * 0.33} />
    </>
  )
}

function FlightRoute({ nodes }: { nodes: MapNode[] }) {
  const sorted = useMemo(() => [...nodes].sort((a, b) => a.node_sort - b.node_sort), [nodes])
  return (
    <>
      {sorted.slice(0, -1).map((n, i) => (
        <FlightArc key={i} from={n} to={sorted[i + 1]} index={i} />
      ))}
    </>
  )
}

// 节点标签手动偏移 [x偏移, y偏移]（北=+y, 东=+x；1 单位 = 1 经/纬度）
// 用点：① 避开相邻标签；② 避开省名水印（水印在省质心，不参与点位标签的防重叠）
const NODE_LABEL_OFFSET: Record<number, [number, number]> = {
  7: [-1.5, 1.5], // 飞夺泸定桥：西1.5、北1.5
  5: [1.5, 1.5],   // 娄山关：东1.5、北1.5
  1: [-1.0, 3.0],  // 瑞金：西1、北3
  8: [0, -3.0],    // 激战腊子口：原自动落在点位北侧，压住「甘肃省」水印下缘（实测纵向重叠 2px）
                   // → 改到点位正南约 1.6 度处（东移会让窄屏蹭到「陕西省」水印，故不加东向偏移）
}

// ---------- 节点标记 ----------
function NodeMarker({
  node,
  selected,
  onSelect,
}: {
  node: MapNode
  selected: boolean
  onSelect: (n: MapNode) => void
}) {
  // 窄屏判定（手机端）：用于放大点击热区、收敛标签数量
  const width = useThree((s) => s.size.width)
  const isNarrow = width < 768
  const [x, y] = project(Number(node.longitude), Number(node.latitude))
  const color = TYPE_COLOR[node.node_type] ?? '#ff5252'
  const baseR = node.node_type === 2 ? 0.38 : 0.55
  const r = selected ? baseR + 0.15 : baseR
  // 触屏点击代理球半径：手机端 3.5 倍、PC 端 1.4 倍
  // （PRD 2.1.5 点位标记放大、适配手指点击、避免误触；3.5 倍下 390px 竖屏热区直径约 28px，
  //  仍小于相邻点位间距（最短约 3.8 世界单位），不会互相抢点击）
  const hitR = r * (isNarrow ? 3.5 : 1.4)
  return (
    <group position={[x, y, PLATE_TOP + 0.1]}>
      {/* 透明点击代理球：承载 onClick，把小屏上难点的小球热区放大 */}
      <mesh
        onClick={(e) => { e.stopPropagation(); onSelect(node) }}
        frustumCulled={false}
      >
        <sphereGeometry args={[hitR, 16, 16]} />
        <meshBasicMaterial transparent opacity={0} depthWrite={false} />
      </mesh>
      {/* 可见小球：不参与射线拾取，点击统一由代理球处理，避免误触/重复触发 */}
      <mesh raycast={() => null} frustumCulled={false}>
        <sphereGeometry args={[r, 24, 24]} />
        <meshStandardMaterial color={color} emissive={color} emissiveIntensity={0.6} />
      </mesh>
    </group>
  )
}

// ---------- 相机：初始取景 + 点击节点平滑飞行 ----------
function CameraController({
  nodes,
  flyTarget,
}: {
  nodes: MapNode[]
  flyTarget: [number, number, number] | null
}) {
  const { camera, size } = useThree()
  const hasFramed = useRef(false)
  const desired = useRef<THREE.Vector3 | null>(null)

  useEffect(() => {
    if (nodes.length === 0 || hasFramed.current) return
    hasFramed.current = true
    // 取景范围扩大到包含全国（含南海）：经度 75-135, 纬度 18-54
    const minX = 95 - CENTER_LON
    const maxX = 125 - CENTER_LON
    const minY = 22 - CENTER_LAT
    const maxY = 42 - CENTER_LAT
    const cx = (minX + maxX) / 2
    const cy = (minY + maxY) / 2
    const w = maxX - minX
    const h = maxY - minY
    const fov = (camera as THREE.PerspectiveCamera).fov * (Math.PI / 180)
    const aspect = size.width / size.height
    const distH = h / 2 / Math.tan(fov / 2)
    const distW = w / 2 / (Math.tan(fov / 2) * aspect)
    // 竖屏窄屏：distW 已按 aspect 自适应取大，再乘手机端系数留出顶栏/页脚遮挡余量，确保全国不被裁切
    const isNarrow = size.width < 768
    const dist = Math.max(distH, distW) * (isNarrow ? 1.25 : 1.15)
    camera.position.set(cx, cy - 5, dist)
    camera.lookAt(cx, cy, 0)
    camera.updateProjectionMatrix()
  }, [nodes, camera, size])

  useEffect(() => {
    if (flyTarget) {
      desired.current = new THREE.Vector3(flyTarget[0], flyTarget[1] - 2, flyTarget[2])
    }
  }, [flyTarget])

  useFrame(() => {
    if (desired.current) {
      camera.position.lerp(desired.current, 0.06)
      camera.lookAt(desired.current.x, desired.current.y, 0)
      if (camera.position.distanceTo(desired.current) < 0.3) {
        desired.current = null
      }
    }
  })

  return null
}

// ---------- 点位标签层（自绘屏幕空间标签） ----------
// 为什么不用 drei <Html>：drei 为每个标签单独 ReactDOM.createRoot(el)，并在 layout effect 里异步 render；
// 若该 effect 首次运行时 group ref 尚未就绪（或 root 随后被卸载），初始渲染会**永久丢失**，
// 表现为个别点位标签（如湘江战役）在页面上始终不显示（已实测复现）。
// 这里改为在普通 React 树里渲染标签 DOM，由 useFrame 逐帧把世界坐标投影到屏幕并写 transform，彻底规避该竞态。
type MapLabelSpec = {
  id: number
  text: string
  /** 标签种类：起点 / 终点 / 战斗（决定配色） */
  kind: 'start' | 'end' | 'battle'
  /** 世界坐标（已含手动偏移） */
  world: [number, number, number]
  /** 是否允许显示（窄屏标签收敛规则在 MapScene 里算好；起点/终点恒显示） */
  visible: boolean
  /** 防重叠优先级：0 起点/终点 > 1 选中点位 > 2 其他战斗点位 */
  priority: number
}

function MapLabelProjector({
  labels,
  refs,
}: {
  labels: MapLabelSpec[]
  refs: { current: Record<number, HTMLDivElement | null> }
}) {
  const { camera, size } = useThree()
  const cache = useRef<Record<number, string>>({})
  const boxes = useRef<Record<number, { w: number; h: number; key: string }>>({})
  const vec = useRef(new THREE.Vector3())
  useFrame(() => {
    if (!size.width || !size.height) return
    camera.updateMatrixWorld()

    // 1) 投影到屏幕（NDC → CSS 像素），得到每个标签的中心点
    const entries: { l: MapLabelSpec; cx: number; cy: number; show: boolean }[] = []
    for (const l of labels) {
      const el = refs.current[l.id]
      if (!el) continue
      const v = vec.current.set(l.world[0], l.world[1], l.world[2]).project(camera)
      entries.push({
        l,
        cx: Math.round((v.x * 0.5 + 0.5) * size.width),
        cy: Math.round((-v.y * 0.5 + 0.5) * size.height),
        show: l.visible && v.z <= 1, // v.z > 1 为相机背后
      })
    }

    // 2) 量标签尺寸（按文案缓存，避免逐帧读布局；用 visibility 隐藏以保留布局盒）
    for (const e of entries) {
      const el = refs.current[e.l.id]!
      const c = boxes.current[e.l.id]
      if (!c || c.key !== e.l.text) {
        boxes.current[e.l.id] = { w: el.offsetWidth || 56, h: el.offsetHeight || 20, key: e.l.text }
      }
    }

    // 3) 防重叠：优先级高的先占位，冲突时上下微调，仍冲突才隐藏
    //    （起点/终点优先级最高，绝不会被战斗标签挤掉；窄屏压缩后也保证可读）
    const placed: { x: number; y: number; w: number; h: number }[] = []
    const result = new Map<number, { show: boolean; cx: number; cy: number }>()
    const ordered = entries.filter((e) => e.show).sort((a, b) => a.l.priority - b.l.priority || a.l.id - b.l.id)
    for (const e of ordered) {
      const { w, h } = boxes.current[e.l.id]
      let cy = e.cy
      let ok = false
      for (const dy of [0, h + 3, -(h + 3), 2 * (h + 3), -2 * (h + 3)]) {
        const x = e.cx - w / 2
        const y = e.cy - h / 2 + dy
        if (!placed.some((p) => x < p.x + p.w && p.x < x + w && y < p.y + p.h && p.y < y + h)) {
          cy = e.cy + dy
          placed.push({ x, y, w, h })
          ok = true
          break
        }
      }
      result.set(e.l.id, { show: ok, cx: e.cx, cy })
    }

    // 4) 落样式
    for (const e of entries) {
      const el = refs.current[e.l.id]!
      const r = result.get(e.l.id)
      const show = !!r && r.show
      const sig = show ? `${r!.cx},${r!.cy}` : 'hide'
      if (cache.current[e.l.id] === sig) continue
      cache.current[e.l.id] = sig
      el.style.visibility = show ? 'visible' : 'hidden'
      if (show) el.style.transform = `translate3d(${r!.cx}px, ${r!.cy}px, 0) translate(-50%, -50%)`
    }
  })
  return null
}

export default function MapScene({
  nodes,
  selectedId,
  onSelect,
  flyTarget,
  lang,
}: {
  nodes: MapNode[]
  selectedId: number | null
  onSelect: (n: MapNode) => void
  flyTarget: [number, number, number] | null
  lang: string
}) {
  // Canvas 级参数（dpr / antialias / 缩放范围）需在 Canvas 之外决定，用媒体查询同步屏幕宽度
  const isNarrow = useIsNarrow()
  // 点位标签：世界坐标在此算好（含奇偶错位与手动偏移），DOM 由覆盖层渲染，投影交给 MapLabelProjector
  const labelRefs = useRef<Record<number, HTMLDivElement | null>>({})
  const mapLabels = useMemo<MapLabelSpec[]>(
    () =>
      nodes
        .filter((n) => n.node_type === 1 || n.node_type === 2 || n.node_type === 3)
        .map((n) => {
          const [x, y] = project(Number(n.longitude), Number(n.latitude))
          const selected = n.id === selectedId
          const isBattle = n.node_type === 2
          // 战斗点位小球半径 0.38（选中放大到 0.53）；起点/终点 0.55
          const r = isBattle ? (selected ? 0.53 : 0.38) : 0.55
          const baseOffsetY = n.node_sort % 2 === 0 ? r + 1.0 : -r - 1.0
          const [offX, offY] = NODE_LABEL_OFFSET[n.id] ?? [0, 0]
          const prefix =
            n.node_type === 1 ? (lang === 'en-US' ? 'Start: ' : '起点：')
            : n.node_type === 3 ? (lang === 'en-US' ? 'End: ' : '终点：')
            : ''
          return {
            id: n.id,
            text: `${prefix}${n.name ?? ''}`,
            kind: n.node_type === 1 ? 'start' : n.node_type === 3 ? 'end' : 'battle',
            world: [x + offX, y + baseOffsetY + offY, PLATE_TOP + 0.4] as [number, number, number],
            // 窄屏标签收敛：战斗点位仅显示所选 + node_sort 偶数；起点/终点是路线锚点，恒显示
            visible: !isBattle || !isNarrow || selected || n.node_sort % 2 === 0,
            // 防重叠优先级：起点/终点 > 选中点位 > 其他点位
            priority: isBattle ? (selected ? 1 : 2) : 0,
          }
        }),
    [nodes, selectedId, isNarrow, lang],
  )
  return (
    <>
      <Canvas
        camera={{ position: [0, 0, 30], fov: 45, near: 0.1, far: 800 }}
        dpr={[1, isNarrow ? 1.5 : 2]}
        gl={{ antialias: !isNarrow }}
      >
      <color attach="background" args={['#050d1a']} />
      <ambientLight intensity={0.7} />
      <directionalLight position={[10, 10, 20]} intensity={1.3} />
      <directionalLight position={[-10, -5, 10]} intensity={0.35} color="#88aaff" />
      <CameraController nodes={nodes} flyTarget={flyTarget} />
      <ChinaPlate lang={lang} />
      <FlightRoute nodes={nodes} />
      {nodes.map((n) => (
        <NodeMarker key={n.id} node={n} selected={n.id === selectedId} onSelect={onSelect} />
      ))}
      <MapLabelProjector labels={mapLabels} refs={labelRefs} />
      <OrbitControls
        enablePan
        enableZoom
        // 桌面端保留原有左键旋转行为；触屏单独映射为单指平移/双指缩放+平移
        // （PRD 2.1.5 地图支持双指缩放、触屏拖拽）
        enableRotate
        touches={{ ONE: THREE.TOUCH.PAN, TWO: THREE.TOUCH.DOLLY_PAN }}
        mouseButtons={{ LEFT: THREE.MOUSE.ROTATE, MIDDLE: THREE.MOUSE.DOLLY, RIGHT: THREE.MOUSE.PAN }}
        minDistance={isNarrow ? 3 : 4}
        maxDistance={isNarrow ? 120 : 300}
        enableDamping
        dampingFactor={0.1}
      />
      </Canvas>
      {/* 点位标签覆盖层：与画布同坐标系（都铺满 .map-wrap），z-index 8 低于起点/终点角标(190) */}
      <div className="node-label-layer" aria-hidden="true">
        {mapLabels.map((l) => (
          <div
            key={l.id}
            ref={(el) => {
              labelRefs.current[l.id] = el
            }}
            className={`node-label is-${l.kind}${l.id === selectedId ? ' active' : ''}`}
            style={{ visibility: 'hidden' }}
          >
            {l.text}
          </div>
        ))}
      </div>
    </>
  )
}
