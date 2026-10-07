# 红军长征足迹数字展 - 前端

> 技术栈：React 19 + TypeScript + Vite 6 + Three.js（@react-three/fiber v9 + drei）
> 后端：FastAPI（127.0.0.1:8000）；开发态由 vite proxy 转发 `/api`、`/static`、`/health`

## 启动

```bash
cd frontend
npm install          # 已安装则跳过
npm run dev          # http://localhost:5173
npm run build        # 生产构建 → dist/
npx tsc --noEmit     # 类型检查
```

> 推荐在项目根目录执行 `start.bat` 一键启动前后端（详见根 README）；后端未启动时页面会提示接口失败。

## 功能模块

| 模块 | 说明 |
|---|---|
| 3D 地图 + 路线 | 本地 GeoJSON 三级回退（本地 → 远端 → 粗糙轮廓）；起终点与 7 个战斗点位飞线连线；移动端双指缩放 / 单指平移、点位热区放大 |
| 点位标签层 | **自绘屏幕空间标签**（普通 React 树 + `useFrame` 投影，替代 drei `<Html>` 的独立 root）：起点 / 7 场战斗 / 终点共 9 个标签稳定显示、逐帧防重叠（优先级：起终点 > 选中 > 其他）、不拦截点击 |
| 战斗详情 | 故事梗概 / 敌我兵力 / 战斗过程 / 历史意义 + 关联诗词；讲解 TTS、诗词独立音轨、连续播放 |
| 人物专题 | **65 位**（知识库人物页全量入库）：搜索（中文名 / 英文名 / 拼音全拼 / 声母缩写 / 职务 / 籍贯）、按长征部队筛选（红一 · 红二 · 红四方面军、红二十五军、中央机关及其他）、**默认按姓名拼音排序**；生卒 / 籍贯 / 任职 / 肖像 / 关联战役 |
| 答题研学 | **75 题双语**（7 场战斗每场 10 题）；自由练习、闯关（按长征时间线 7 关线性解锁）、错题本、学习统计、电子证书（canvas 导出 PNG） |
| 知识问答 | DeepSeek 依 `index.md` 定位 + 本地词法检索；默认只引用 `wiki/` 权威层，返回引用页面 |
| 声音设置 | 背景音乐（纯音乐，默认关闭）+ 音乐 / 讲解音量 + 三场景音色（战斗讲解 / 诗词朗诵 / 人物朗读）；偏好存 localStorage |
| 管理后台 | A01~A09：节点 / 人物 / 题库 / 素材 / 知识库审核 / 统计 / 系统设置（三角色权限） |
| 中英双语 | UI、点位、史料、人物、诗词、题目、证书全量双语；角色标签经 `labels.ts` 按语言渲染 |
| 移动端适配 | 响应式断点、汉堡菜单、44px 触控可达、安全区、禁横向滚动、资源懒加载 |

## 目录结构

```
src/
├── main.tsx              # 入口
├── App.tsx               # 主组件（全局状态、语言、BGM、各面板挂载）
├── api.ts                # fetch 封装（/api 代理）
├── types.ts              # 与后端接口一一对应的类型定义
├── prefs.ts              # 音频偏好（localStorage）+「场景 → voice_type」唯一映射
├── labels.ts             # 角色/权限标签中英映射
├── personPinyin.ts       # 人物拼音索引（搜索与排序用，随知识库人物页重新生成）
├── App.css               # 全局主题、地图与面板布局、响应式
├── person.css / exam.css / admin.css   # 人物 / 答题 / 后台的分模块样式
└── components/
    ├── MapScene.tsx            # Three.js 场景（省界、路线、点位、自绘标签层、相机控制）
    ├── DetailPanel.tsx         # 战斗详情 + 讲解与诗词音轨
    ├── PersonSidebar.tsx       # 人物专题（搜索 / 筛选 / 拼音排序）
    ├── SettingPanel.tsx        # 声音设置
    ├── AuthPanel.tsx / ChangePasswordPanel.tsx    # 登录注册 / 修改密码
    ├── KnowledgeChat.tsx + knowledge.css          # 知识问答浮层
    ├── ExamPanel.tsx / CertificateView.tsx        # 答题研学入口 / 电子证书
    ├── RouteSchematic.tsx                         # 路线示意图（SVG，按系统点位自动绘制）
    ├── AdminConsole.tsx                           # 管理后台外壳
    ├── exam/    LevelView · QuizRunner · WrongBookView · StatsView · shared
    └── admin/   DashboardTab · NodesTab · PersonsTab · QuestionsTab · AssetsTab · KnowledgeTab · StatsTab · SettingsTab · common
```

## 维护约定

- **音色**：一律经 `prefs.ts` 的 `voiceTypeFor(scene, gender)` 取后端 `voice_type`，不在组件内散写；战斗 / 诗词 / 人物面板内均不提供音色开关（统一收到「声音设置」）。
- **人物拼音索引**：`personPinyin.ts` 由知识库人物页 slug（slug 即标准拼音）生成，声母缩写表为人工核对；**新增人物页后需重新生成**，否则新人物无法按拼音检索/排序。
- **样式**：按模块分文件维护，避免全部堆进 `App.css`。
- **层级**：`.map-wrap` 建立层叠上下文（地图层整体在弹窗之下）；地图内标签 z-index 8~14 < 顶栏 200/210。
