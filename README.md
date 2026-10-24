# 红军长征足迹数字展系统

> 以 3D 中国地图为载体，交互式呈现中央红军长征完整路线，集成史料阅览、语音讲解、红色影像、LLM 知识库、人物专题、答题研学（闯关 + 电子证书）、管理后台的数字化展陈平台。支持中英双语与 PC / 平板 / 手机多端访问。

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | React 19 + TypeScript + Vite + Three.js / R3F（drei） |
| 地图 | 本地化 DataV 省级 GeoJSON + ExtrudeGeometry 3D 板块（`public/china-provinces.json`，475KB） |
| 后端 | FastAPI (Python) + Uvicorn + APScheduler（支持移出进程由 `worker.py` 运行） |
| 数据库 | MySQL 8.0（16 张基础表 + V2 迁移 5 张表 + V3 审计表 1 张 = 22 张） |
| 认证 | 标准库实现的 PBKDF2-SHA256 密码哈希 + HS256 JWT（无 passlib/python-jose 依赖） |
| 知识库 | llm-wiki（Markdown 页面仓库，无向量库；人工审核 diff 后生效） |
| LLM | DeepSeek API（问答 / 摄取 / 出题 / Lint） |
| 语音 | edge-tts（中英双语、多音色、LRU 磁盘缓存） |
| 多实例（可选） | Redis（分布式限流 + 定时任务单跑锁）+ 对象存储（SigV4，素材共享） |

> 依赖边界：认证与 JWT 使用 Python 标准库实现，数据库结构变更使用 `sql/*.sql` 脚本，**未引入** passlib / python-jose / alembic。

## 目录结构

```
LongMarch/
├── start.bat / stop.bat          # 一键启动 / 停止（Windows，双击即可）
├── start-all.ps1                 # 启动脚本实现（UTF-8 BOM，含前置检查与就绪轮询）
├── backend/                      # FastAPI 后端
│   ├── app/
│   │   ├── main.py               # 入口：路由装配、中间件（限流/安全头/请求ID/审计）、静态挂载、定时任务
│   │   ├── config.py             # 配置（.env）
│   │   ├── database.py           # 引擎与会话
│   │   ├── core/                 # security（密码/JWT/权限）、uploads（魔数+尺寸校验）、
│   │   │                         # http_guard（安全头/请求ID）、rate_limit（令牌桶/Redis 窗口）、
│   │   │                         # audit（后台写操作审计）、redis_client（纯标准库 RESP 客户端）
│   │   ├── models/               # 22 个 ORM 模型（含 user/exam/config/knowledge/audit）
│   │   ├── routers/              # auth/site/map/battle/person/exam/knowledge/tts/admin/admin_knowledge
│   │   ├── schemas/              # 响应包装 ok() 与入参模型
│   │   └── services/             # crawler / knowledge_wiki / kb_review / kb_lint / llm / tts_cache /
│   │                             # storage（local+OSS）/ exam_service / task_lock（任务单跑锁）
│   ├── knowledge-base/           # llm-wiki 知识库（wiki 286 页 + raw 101 份）
│   │   ├── SCHEMA.md             # LLM 维护知识库的行为准则
│   │   ├── raw/                  # 原始史料（events / battles / persons / ingest，只读）
│   │   ├── wiki/                 # 结构化页面（battles / persons / events / concepts / sources，审核后生效）
│   │   ├── index.md / log.md / crawl_log.md / audit_report.md / lint_report.md / lint_baseline.json
│   │   └── .pending/ .approved/ .rejected/ .archive/   # 待审快照 / 审核归档 / 驳回 / 历史版本（运行时生成）
│   ├── scripts/                  # 采集：crawl_once / daily_crawl.bat / register_daily_crawl.ps1
│   │                             # 治理：kb_audit / kb_ingest_batch / kb_translate / kb_reindex / kb_xref /
│   │                             #       kb_retrieval_check / kb_lint_baseline / kb_archive_ingest
│   │                             # 内容：gen_exam_questions / import_kb_persons / import_kb_battles / gen_person_pinyin
│   │                             # 运维：smoke_test / set_passwords / backup_db
│   ├── tests/                    # 标准库 unittest（45 用例：安全/上传/限流/存储/Redis/任务锁/HTTP 契约）
│   ├── worker.py                 # 独立定时任务进程（SCHEDULER_MODE=external 时使用）
│   ├── backups/                  # 数据库备份（backup_db.py 生成，保留 14 份）
│   ├── static/                   # audio（TTS 缓存）/ uploads（A06 上传素材）
│   ├── requirements.txt          # 依赖已锁定精确版本
│   └── .env.example
├── frontend/                     # React 前端
│   ├── src/
│   │   ├── api.ts                # 全部接口客户端（唯一契约来源）
│   │   ├── types.ts              # 全站类型
│   │   ├── App.tsx               # 应用外壳：顶栏/移动端菜单/登录态/页脚/面板调度
│   │   ├── App.css               # 全局与响应式样式（≤768px / 769–1024px）
│   │   └── components/           # MapScene / DetailPanel / RouteSchematic / PersonSidebar /
│   │                             # ExamPanel + CertificateView / KnowledgeChat / SettingPanel /
│   │                             # AuthPanel / AdminConsole(+admin/ 子页签)
│   └── public/
│       ├── china-provinces.json  # 本地化省级 GeoJSON（首选，三级回退）
│       ├── videos/               # 影视片段（*.mp4 授权未确认已排除，保留目录说明 README）
│       ├── subtitles/            # 中英双语 WebVTT 字幕（当前为占位字幕）
│       └── bgm.mp3               # 背景音乐（懒加载；授权未确认已排除）
├── sql/                          # init_schema.sql + 4 个种子脚本 + migration_v2.sql
└── docs/                         # PRD、设计文档、API 清单、部署运维说明、待优化清单
```

## 快速启动

### 前置条件
- Python 3.10+（实测 3.13）
- Node.js 18+（实测 24）
- MySQL 8.0（库名 `long_march`）

### 0. 一键启动（推荐，Windows）

数据库初始化完成后，**双击项目根目录的 `start.bat`** 即可：脚本会做前置检查（虚拟环境 / `.env` / `node_modules` / MySQL 端口 / 端口占用），在**两个独立窗口**分别启动后端与前端，等待服务就绪后打印访问地址与默认账号，并自动打开浏览器。

```bat
start.bat                 :: 启动前后端并打开浏览器
start.bat -NoBrowser      :: 只启动，不开浏览器
stop.bat                  :: 停止服务（并按端口结束本脚本启动的窗口）
stop.bat -DryRun          :: 只列出会被结束的进程，不实际执行
```

- 服务运行在独立窗口，可直接查看 uvicorn / vite 日志；关闭窗口即停止对应服务。
- 脚本**不会自动安装依赖**：缺少 `backend\.venv`、`backend\.env` 或 `frontend\node_modules` 时会给出明确命令后退出（对应下面的步骤 1~3）。
- 若端口已被占用，脚本会跳过启动该服务并提示（可用 `stop.bat` 清理旧进程）。

### 1. 初始化数据库（注意包含 V2 迁移）
```bash
cd sql
mysql -u root -p < init_schema.sql
mysql -u root -p < seed_data.sql
mysql -u root -p < seed_battles.sql
mysql -u root -p < seed_persons.sql
mysql -u root -p < seed_exam.sql
mysql -u root -p < migration_v2.sql   # 用户/闯关/证书/审核/配置 + 素材扩展（幂等，可重复执行）
```

### 2. 启动后端
```bash
cd backend
cp .env.example .env                              # 首次：填 DATABASE_URL / SECRET_KEY / LLM_API_KEY
.venv/Scripts/pip install -r requirements.txt     # 首次
.venv/Scripts/python -m uvicorn app.main:app --port 8000
# 接口自检（另开终端）
.venv/Scripts/python scripts/smoke_test.py        # 加 --with-llm 可一并验证 LLM 问答与 Lint
```

### 3. 启动前端
```bash
cd frontend
npm install
npm run dev -- --port 5173
```

### 4. 访问
- 前端：http://localhost:5173
- 后端 API 文档：http://localhost:8000/docs
- 健康检查：http://localhost:8000/health

## 默认账号

| 账号 | 密码 | 角色 | 权限 |
|---|---|---|---|
| `admin` | `Lm@Admin#2026` | 管理员 | 后台 A01~A09 全部功能 |
| `teacher` | `Lm@Teach#2026` | 讲师 | 仪表盘 + 学习统计 |
| `learner` | `Lm@Learn#2026` | 研学学习者 | 前台学习者功能（答题闯关/错题本/证书）；**测试账号，保留不删除** |
| —— | —— | 研学学习者 | 也可在前台自助注册（右上角「登录/注册」） |

> 口令已于 P0 安全加固时从弱口令升级（旧 `Admin@123456` / `Learner@123456` 已失效）；批量改密用 `backend/scripts/set_passwords.py`。
> 登录后点右上角头像 → **修改密码** 即可自助改密（原密码校验 + 两次输入一致性校验）。
> ⚠️ 上线前必须修改这几个默认口令，并替换 `.env` 中的 `SECRET_KEY`（非 DEBUG 模式下若仍为开发默认值，后端会拒绝启动）。

## 功能模块

| 模块 | 状态 | 说明 |
|---|---|---|
| 3D 地图 + 长征路线 | ✅ | 本地 GeoJSON 三级回退；移动端双指缩放、单指平移、点位热区放大 |
| 地图点位标签（起点/战斗/终点） | ✅ | 自绘屏幕空间标签层（普通 React 树 + `useFrame` 逐帧投影），9 个标签稳定同屏显示、逐帧防重叠（优先级：起点/终点 > 选中 > 其他）、不拦截点击；起点/终点直接标注在地图点位上方 |
| 战斗详情 | ✅ | 梗概/敌我兵力/装备/过程/意义 + 长文本折叠 |
| 历史配图 / 作战示意图 | ✅ | 素材管道（上传+审核+版权标注）+ 依据系统点位自动绘制的路线示意图（真实历史照片待人工上传） |
| TTS 语音讲解 | ✅ | 中英双语、男女声、音量控制、LRU 磁盘缓存、彩词独立音轨 |
| 诗词独立音轨 + 连续播放 | ✅ | 讲解音轨 + 诗词音轨可分别播放，支持连续播放 |
| 电影播放 + 双语字幕 | ✅ | 片段库 + `<track>` 中英字幕切换（当前为占位视频与占位字幕） |
| 人物专题（65 人·可检索） | ✅ | 知识库 65 个人物页全量入库（中英双语：生平简介 / 长征期间主要事迹 / 历史评价），含生卒、籍贯、长征时期任职、关联战役；**支持搜索（中文名 / 英文名 / 拼音全拼 / 声母缩写 / 职务 / 籍贯）与按长征部队筛选（红一 · 红二 · 红四方面军、红二十五军、中央机关及其他），默认按姓名拼音排序**；肖像 **65/65 全量**（统一中心裁 3:4 → JPG q85，`resource_asset` 登记并带授权提示） |
| 答题研学（75 题双语） | ✅ | 7 场战斗每场 10 题（`gen_exam_questions.py` 依知识库 LLM 生成 + 逐字落地校验 + 幂等去重）；自由练习 / 闯关 / 错题本 / 学习统计 |
| 闯关 + 电子证书 | ✅ | 按长征时间线 7 关线性解锁，通关自动签发中英双语证书，canvas 导出 PNG |
| 错题本 + 答题统计 | ✅ | 按最新作答判定，可重练消错；管理员端高频错题统计 |
| 知识问答（DeepSeek） | ✅ | 读 index → 定位页面 → 钻取作答，返回引用页面路径；**默认只引用 `wiki/` 权威层**（`KB_CITATION_SCOPE` 可切换为含 `raw/` 原始素材，并显式标注「未经审核」） |
| 知识库审核 diff 流程 | ✅ | LLM 生成页面先入待审区，人工审 diff 通过后合入 wiki 并同步 index/log（索引按类型/语言分区插入） |
| 史实校验 Lint | ✅ | 8 类结构检查 + LLM 跨页矛盾分析，报告落盘；当前 0 error / 0 warning |
| 知识库治理工具链 | ✅ | `kb_audit`（体检）/`kb_ingest_batch`（批量摄取+审核）/`kb_translate`（中英双语）/`kb_reindex`（索引重建）/`kb_xref`（关联引用治理）/`kb_retrieval_check`（检索自检）/`gen_exam_questions`（依知识库出题）/`import_kb_persons`（人物页入库）/`import_kb_battles`（战例页入库）/`gen_person_pinyin`/`kb_lint_baseline`/`kb_archive_ingest`；当前 **286 页**（zh 143 / en 143，全部 approved；battle 32 / event 33 / person 65 / concept 7 / source 6） |
| 用户权限 / 管理后台 | ✅ | 三角色账号体系 + JWT；后台 A01~A09（节点/人物/题库/素材/知识库/统计/设置） |
| 中英双语切换 | ✅ | UI、点位、史料、人物、诗词、题目、证书全量双语；角色/权限标签按语言显示（管理员 ↔ Administrator） |
| 移动端适配 | ✅ | 响应式断点、汉堡菜单、44px 触控可达、安全区、禁横向滚动、资源懒加载 |
| 安全加固（P0） | ✅ | JWT **12 小时** + 非 DEBUG 模式拒绝使用开发默认密钥启动；接口限流（登录 10/分、TTS·LLM 30/分、其余 300/分，429 带 `Retry-After`）；安全响应头（CSP / X-Frame-Options / Referrer-Policy / Permissions-Policy / COOP）；上传按**文件头魔数 + 图片尺寸**校验；`X-Request-ID` 追踪；后台写操作审计表 `sys_audit_log`；`scripts/backup_db.py` 一键备份（保留 14 份）；种子口令已升级为强口令 |
| 工程化（P1） | ✅ | `backend/tests/` 标准库 unittest（**45 用例**）+ `.github/workflows/ci.yml`（后端测试/体检 + 前端 tsc/build）；后端依赖**锁定版本**；前端**代码分割**（首屏 1307 KB → 192 KB，three/地图按需加载）；全局 ErrorBoundary；弹层 **Esc 关闭 + Tab 焦点陷阱**；`kb_lint_baseline.py` 固化 Lint 基线；拼音索引自动生成；`kb_archive_ingest.py` 归档采集快照 |
| 自动采集 + 定时爬取 | ✅ | 两种模式：`SCHEDULER_MODE=inprocess`（API 进程内，默认）或 `external`（`backend/worker.py` 独立运行，多实例推荐）；另有系统级脚本（任务计划程序，需管理员按需注册） |
| **多实例化（Redis + OSS）** | ✅ | `REDIS_URL` 启用**分布式限流**（Redis 固定窗口，跨实例共享）与**定时任务单跑锁**；`SCHEDULER_MODE=external` + `backend/worker.py` 把调度移出 API 进程；`STORAGE_BACKEND=oss` 的**SigV4 对象存储上传**（无 SDK 依赖）；会话无状态，Redis 故障自动回退进程内 |
| **非路线战例** | ✅ | `long_march_battle.node_id` 改为可空，入库 **11 个非路线战例**（红二/红四/红二十五军 + 吴起镇切尾巴）；人物「参与战役」打通 `node_id=null` 的按 battle_id 打开；无关联战役人物 **30 → 15** |
| 真实纪录片视频 / 历史照片 | ⏳ | **暂缓（待授权）**：需人工按授权来源采集后经后台 A06 上传（合规要求禁止自动全网抓取） |
| BGM 音频压缩 | ✅ | ffmpeg 已安装（加入用户 PATH）；22.1MB → 10.6MB（48kbps 单声道），时长一致 |
| 背景音乐默认开启 | ✅ | **进入即尝试播放**（默认音量 15%），浏览器自动播放策略拦截时**在首次点击/按键/触摸时自动补播**，开关保持"开启"；用户可在「声音设置」随时关闭，关闭后本次会话内不再自动恢复（刷新页面回到开启） |
| 音频偏好持久化 | ✅ | 背景音乐音量（默认 15%）、讲解音量、**三种场景音色**写入 `localStorage`，刷新后仍生效；「声音设置」提供「恢复默认」（同时把背景音乐重新开启） |
| 音色按场景设置 | ✅ | 前台「声音设置」里「战斗讲解 / 诗词朗诵 / 人物朗读」各自选择男声/女声（诗词女声走 `poem_female` 音色），战斗与人物界面内不再出现音色控件 |
| 修改密码 | ✅ | 登录后头像菜单 → 修改密码（原密码校验、两次一致性校验、后端中文错误提示） |
| 顶栏导航分区 | ✅ | 顶栏按「内容导航（人物专题/答题研学/知识问答）」+「工具区（语言/声音设置/账号/收起）」两区用竖线分隔，工具区低调处理；关键按钮带 title 提示；移动端汉堡菜单以横线分节 |

## 定时任务

| 方式 | 触发 | 说明 |
|---|---|---|
| APScheduler | 后端进程存活时（或外部 `worker.py`） | 每日 03:00 知识库采集、04:00 清理 TTS 缓存（`app/main.py` / `worker.py`，均带 Redis 单跑锁） |
| Windows 任务计划程序 | 系统级，与后端无关 | `backend/scripts/register_daily_crawl.ps1`（每天 03:00；**交付时未注册**） |

```powershell
# 先预览（不修改系统状态）
powershell -ExecutionPolicy Bypass -File backend\scripts\register_daily_crawl.ps1 -WhatIf
# 以管理员身份注册 / 取消
powershell -ExecutionPolicy Bypass -File backend\scripts\register_daily_crawl.ps1
powershell -ExecutionPolicy Bypass -File backend\scripts\register_daily_crawl.ps1 -Unregister
```

## 知识库治理流程

```
定向采集/粘贴史料 → LLM 依据 SCHEMA.md 生成页面变更
  → 快照写入 knowledge-base/.pending/<id>/ 并生成 unified diff（不进入 wiki/）
  → 后台 A07 人工审核 diff
       ├─ 通过：合入 wiki/，同步 index.md 与 log.md
       └─ 驳回：快照移入 .rejected/（保留审计轨迹）
```

- 铁律：LLM 无直接发布权；未经审核的页面不会进入 `wiki/`，问答也不会引用。
- 采集源限定为 `docs/知识库素材来源清单.md` 中评估通过的权威公开站点，请求间隔 ≥0.5s。
- 知识库非 git 仓库，diff/回滚使用文件系统快照 + `difflib` 实现。
- 命令行工具（`backend/scripts/`）：`kb_audit.py` 体检、`kb_ingest_batch.py` 批量摄取/审核、`kb_translate.py` 中英双语补全、`kb_reindex.py` 索引重建、`kb_xref.py` 关联引用治理、`kb_retrieval_check.py` 检索自检（不调用 LLM）、`gen_exam_questions.py` 依知识库出题、`import_kb_persons.py` 人物页入库、`smoke_test.py` 端到端冒烟、`crawl_once.py` 手动采集。
- 例行维护、体检项、已知史料分歧与 RAW 消化进度见 **[知识库治理说明](docs/红军长征足迹数字展系统-知识库治理说明.md)**（当前：wiki **286 页**全部 approved、结构问题 0、Lint 0 告警、raw 82 份已消化 69 份）。

## 环境变量（backend/.env）

| 变量 | 说明 |
|---|---|
| `DATABASE_URL` | MySQL 连接串 |
| `SECRET_KEY` | JWT 签名密钥（**上线必须替换**；非 DEBUG 下仍为开发默认值会拒绝启动） |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | 令牌有效期（默认 **720 分钟 = 12 小时**） |
| `REQUIRE_SECURE_SECRET` | 是否开启"禁止开发默认密钥启动"守卫（默认 `true`） |
| `CORS_ORIGINS` | 前端地址白名单 |
| `RATE_LIMIT_ENABLED` / `RATE_LIMIT_LOGIN_PER_MIN` / `RATE_LIMIT_EXPENSIVE_PER_MIN` / `RATE_LIMIT_API_PER_MIN` | 接口限流（默认开；登录 10、TTS·LLM 30、其余 300 次/分） |
| `SECURITY_HEADERS_ENABLED` | 安全响应头（CSP / X-Frame-Options 等，默认开） |
| `LLM_API_BASE` / `LLM_API_KEY` / `LLM_MODEL` | DeepSeek 等 OpenAI 兼容接口 |
| `WIKI_ROOT` | 知识库根目录（默认 `knowledge-base`） |
| `KB_CITATION_SCOPE` | 问答引用范围：`wiki`（默认，只引用经审核的 `wiki/` 权威层）｜`wiki_raw`（允许 `raw/` 原始素材，回答与引用会标注「未经审核」） |
| `UPLOAD_MAX_BYTES` | 素材上传上限（默认 8MB） |
| `STORAGE_BACKEND` | `local`（写 `backend/static/uploads`）/ `oss`（SigV4 对象存储，多实例共享） |
| `REDIS_URL` | Redis 地址；**留空 = 单实例**（限流与任务锁退回进程内/本地文件锁） |
| `SCHEDULER_MODE` | `inprocess`（默认，API 进程内跑定时任务）/ `external`（由 `backend/worker.py` 运行，多实例推荐） |
| `OSS_ENDPOINT` / `OSS_REGION` / `OSS_BUCKET` / `OSS_ACCESS_KEY_ID` / `OSS_ACCESS_KEY_SECRET` / `OSS_PUBLIC_BASE` / `OSS_PATH_PREFIX` | 对象存储配置（`STORAGE_BACKEND=oss` 时生效） |
| `TTS_CACHE_MAX_FILES` | TTS 缓存文件数上限（默认 100，LRU 清理） |

## 开发文档

| 文档 | 内容 |
|---|---|
| [PRD](docs/红军长征足迹数字展系统-PRD.md) | 产品需求与验收标准 |
| [全面项目设计文档](docs/红军长征足迹数字展系统-全面项目设计文档.md) | 系统架构与模块设计 |
| [数据库设计文档](docs/红军长征足迹数字展系统-数据库设计文档.md) | 16 张基础表 DDL 与 ER 关系（V2 迁移见 `sql/migration_v2.sql`，V3 审计表见 `sql/migration_v3.sql`，V4 非路线战例见 `sql/migration_v4.sql`） |
| [知识库 Schema 约定](docs/红军长征足迹数字展系统-知识库Schema约定.md) | LLM 摄取/问答/Lint 行为准则 |
| [知识库治理说明](docs/红军长征足迹数字展系统-知识库治理说明.md) | 引用红线（wiki/raw）、治理流程、工具链、例行维护、体检与萃取记录、待人工核对项 |
| [地图模块设计文档](docs/红军长征足迹数字展系统-地图模块设计文档.md) | 地图渲染与交互设计 |
| [原型页面清单](docs/红军长征足迹数字展系统-原型页面清单.md) | U01~U14 / A01~A09 页面清单 |
| [API 接口清单](docs/红军长征足迹数字展系统-API接口清单.md) | 全部接口、响应结构、闯关判分口径、已知限制 |
| [部署与运维说明](docs/红军长征足迹数字展系统-部署与运维说明.md) | 启动流程、系统级定时任务、缓存/存储/字幕/视频替换、安全清单 |
| [待优化清单](docs/红军长征足迹数字展系统-待优化清单.md) | 迭代状态、未完成项原因、下一轮建议 |
| [优化点评估](docs/红军长征足迹数字展系统-优化点评估.md) | 全项目优化点分级评估（P0 上线阻断 / P1 质量体验 / P2 增强）+ **缺失材料清单** + 排期建议 |
| [知识库素材来源清单](docs/知识库素材来源清单.md) | 采集源评估结论 |
| [UI 验收截图](docs/ui-screenshots/README.md) | 分轮浏览器断言记录（每轮 10~30+ 项）与各页面截图（含历轮缺陷修复留档） |
| [待补人物肖像清单](docs/待补人物肖像清单.md) | 缺图人物名单（姓名 / slug / 生卒 / 籍贯 / 长征任职 / 目标文件名）+ 处理规范与入库步骤 |
| [素材版权说明](docs/素材版权说明.md) | 文档/截图/地图数据/音频/视频/史料的来源与授权状态、公开前检查清单 |

## 许可证与素材版权

| 类别 | 授权 | 文件 |
|---|---|---|
| 源代码 | MIT，Copyright (c) 2026 guoxiaolei2025 | [LICENSE](LICENSE) |
| 第三方组件 | 各自原始许可证（含 `edge-tts` LGPL-3.0，本项目以 pip 依赖调用且未修改） | [NOTICE](NOTICE) |
| 文档 / 截图 / 自撰字幕 | CC BY-SA 4.0，署名 guoxiaolei2025 | [素材版权说明](docs/素材版权说明.md) |
| 地图数据 | 阿里 DataV.GeoAtlas，需遵守其使用条款 | [素材版权说明](docs/素材版权说明.md) |

> 🚫 `frontend/public/bgm.mp3`、`frontend/public/videos/*.mp4`、`backend/knowledge-base/raw/**`
> 三类素材授权未确认，**已在 `.gitignore` 中排除、不随仓库分发**。缺失时功能自动降级
> （无背景音乐 / 播放器为空 / 知识问答仅引用 `wiki/`），**不影响系统运行**；
> 部署方自行放置的方式见 [素材版权说明](docs/素材版权说明.md)。
