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

// 节点标签手动偏移 [x偏移, y偏移]（北=+y, 东=+x）
const NODE_LABEL_OFFSET: Record<number, [number, number]> = {
  7: [-1.5, 1.5], // 飞夺泸定桥：西1.5、北1.5
  5: [1.5, 1.5],   // 娄山关：东1.5、北1.5
  1: [-1.0, 3.0],  // 瑞金：西1、北3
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
  const baseOffsetY = node.node_sort % 2 === 0 ? r + 1.0 : -r - 1.0
  const [offX, offY] = NODE_LABEL_OFFSET[node.id] ?? [0, 0]
  // 手机端标签防重叠：仅显示所选节点 + node_sort 为偶数的节点标签
  const showLabel = node.node_type === 2 && (!isNarrow || selected || node.node_sort % 2 === 0)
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
      {showLabel && (
        // 不设 distanceFactor：保持标签为固定屏幕像素尺寸。
        // 若设 distanceFactor，初始取景距离在竖屏手机上约 80 世界单位、点击飞行后约 8，
        // 同一系数会让标签在 2px 与 100px 之间剧烈变化，故防重叠改用上面的标签数量收敛。
        <Html
          center
          position={[offX, baseOffsetY + offY, 0.3]}
          style={{ pointerEvents: 'none' }}
          zIndexRange={[14, 8]}
          occlude={false}
        >
          <div className={`node-label ${selected ? 'active' : ''}`}>{node.name}</div>
        </Html>
      )}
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
  return (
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
  )
}
