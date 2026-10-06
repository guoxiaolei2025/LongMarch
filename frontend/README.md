# 红军长征足迹数字展 - 前端

> 技术栈：React 19 + TypeScript + Vite 6 + Three.js（@react-three/fiber v9 + drei）
> 后端：FastAPI（localhost:8000），通过 vite proxy `/api` 转发

## 启动

```bash
cd frontend
npm install        # 已安装则跳过
npm run dev        # http://localhost:5173
```

> 先确保后端已启动：`cd backend && .\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000`

## 功能

- **Three.js 地图**：深色底图 + 简化中国轮廓 + 长征路线连线（瑞金→吴起镇）+ 9 个点位标记（起点绿 / 战斗红 / 终点金）
- **点位交互**：点击红色点位弹出战斗详情（故事梗概 / 敌我兵力 / 战斗过程 / 历史意义）
- **人物专题**：右上角"人物专题"打开侧栏，10 位长征核心人物列表 + 详情
- **中英双语**：右上角切换 EN/中文，全部数据按 lang 参数重新请求
- **移动端适配**：响应式布局（详情面板底部弹出、人物侧栏全宽）

## 目录结构

```
src/
├── main.tsx            # 入口
├── App.tsx             # 主组件（状态管理、语言切换）
├── App.css             # 深色主题 + 响应式
├── api.ts              # fetch 封装（/api 代理）
├── types.ts            # 类型定义
└── components/
    ├── MapScene.tsx    # Three.js 场景（轮廓/路线/点位/OrbitControls）
    ├── DetailPanel.tsx # 战斗详情面板
    └── PersonSidebar.tsx# 人物专题侧栏
```

## 后续扩展（未实现，按 PRD 规划）

- 语音朗诵（TTS 接入浏览器 SpeechSynthesis 或后端 TTS 接口）
- 电影播放（人工预收录影视片段后接入 resource_asset）
- 答题研学模块（题库填充完成后实现 /api/question 调用）
- 路线播放动画（沿节点曲线逐点前进动画）
