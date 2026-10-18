# 红军长征足迹数字展系统 - 后端（FastAPI）

> 技术栈：Python 3.10+（实测 3.14.7）/ FastAPI / SQLAlchemy 2.0 / MySQL 8.0 / PyMySQL
> 关联：`../sql/init_schema.sql`（建库）、`../sql/migration_v2~v4.sql`（增量迁移）、《数据库设计文档》
> 可选依赖：Redis（多实例限流/任务锁）、对象存储（SigV4，素材共享）——单实例部署可不配置

## 目录结构

```
backend/
├── app/
│   ├── main.py          # FastAPI 入口：中间件装配（CORS / 请求ID / 安全头 / 审计 / 限流）、路由、静态挂载、定时任务
│   ├── config.py        # 配置（pydantic-settings，读取 .env）
│   ├── database.py      # SQLAlchemy 引擎 / 会话 / Base
│   ├── core/
│   │   ├── security.py     # PBKDF2-SHA256 + HS256 JWT + 权限依赖（标准库实现）
│   │   ├── uploads.py      # 上传校验：扩展名白名单 + 文件头魔数 + 图片尺寸上限
│   │   ├── http_guard.py   # 安全响应头（CSP 等）+ X-Request-ID + 访问日志
│   │   ├── rate_limit.py   # 限流：进程内令牌桶 / Redis 固定窗口（自动选择与回退）
│   │   ├── audit.py        # 后台写操作审计（写 sys_audit_log）
│   │   └── redis_client.py # 极简 RESP 客户端（纯标准库，无 redis 依赖）
│   ├── models/          # ORM 模型（22 张表：16 基础 + V2 5 + V3 审计 1）
│   ├── schemas/         # Pydantic 请求 / 响应模型
│   ├── routers/         # 10 个：auth / site / map / battle / person / exam / knowledge / tts / admin / admin_knowledge
│   └── services/        # llm、knowledge_wiki、kb_review、kb_lint、tts_cache、storage（local/OSS）、
│                        # exam_service、crawler、task_lock（任务单跑锁）
├── scripts/             # 采集 / 治理 / 内容 / 运维脚本（见下）
├── tests/               # 标准库 unittest（45 用例，无 pytest 依赖）
├── worker.py            # 独立定时任务进程（SCHEDULER_MODE=external 时使用）
├── knowledge-base/      # llm-wiki 知识库（wiki 212 页 + raw 101 份 + 审核快照）
├── static/              # 上传素材与生成的音频（挂载于 /static）
├── backups/             # 数据库备份（backup_db.py 生成，保留 14 份）
├── requirements.txt     # 依赖已锁定精确版本
└── .env.example
```

## 快速启动

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
copy .env.example .env          # 修改数据库连接等配置
mysql -u root -p long_march < ../sql/migration_v3.sql   # 审计表（如未执行）
mysql -u root -p long_march < ../sql/migration_v4.sql   # 非路线战例（如未执行）
uvicorn app.main:app --reload --port 8000
```

启动后访问：
- 健康检查：http://127.0.0.1:8000/health
- 接口文档（Swagger）：http://127.0.0.1:8000/docs

其它常用命令：

```bash
python -m unittest discover -s tests -t .   # 单元/接口测试（45 用例）
python scripts/smoke_test.py                # 端到端冒烟（56 项，需服务已启动）
python worker.py                            # 独立定时任务进程（多实例推荐）
python scripts/backup_db.py                 # 数据库备份（mysqldump + gzip）
```

## 接口分组（注册见 `app/main.py`）

| 前缀 | 说明 |
|---|---|
| `/api/auth` | 登录 / 注册 / 当前用户 / 修改密码（三角色 JWT，有效期默认 12 小时） |
| `/api/site` | 站点配置（站名、页脚等） |
| `/api/map` | 地图点位列表（`lang` 切换中英） |
| `/api/battle` | 战斗详情（按 `node_id`）、**非路线战例详情 `GET /by-id/{battle_id}`**、关联诗词/素材/人物、TTS 讲解 |
| `/api/person` | 人物列表（分页；返回生卒 / 籍贯 / 职务 / 部队，供前端检索）与人物详情（生平 / 长征事迹 / 历史评价 / 关联战役；关联战役含 `node_id=null` 的非路线战例） |
| `/api/question` | 答题研学：`/list`、`/submit`、`/levels`、`/level/submit`、`/wrongbook`、`/stats`、`/certificate`、`/certificate/mine` |
| `/api/knowledge` | 知识库问答（返回答案 + 引用页面 + `scope`）、检索自检 |
| `/api/tts` | 语音合成 `/speak`、缓存统计 `/cache/stats`、缓存清理 `/cache/cleanup` |
| `/api/admin` | 管理后台：节点 / 人物 / 题库 / 素材 / 统计 / 配置；知识库任务与审核（任务、`/reviews`、approve / reject / lint）。**所有写操作自动记入 `sys_audit_log`** |

> 全站响应头和错误态约定：每个响应带 `X-Request-ID`；超限返回 `429` + `Retry-After`；鉴权失败 `401`；参数非法 `400/422`。

## 安全与工程化（P0/P1）

| 项 | 实现 |
|---|---|
| 口令 | 种子账号为强口令（见《部署与运维说明》§1.6）；`scripts/set_passwords.py` 一键改密；启动自检仍用旧弱口令会告警 |
| 密钥守卫 | 非 `DEBUG` 模式下 `SECRET_KEY` 仍为开发默认值 → **拒绝启动** |
| JWT | HS256，默认 **720 分钟（12 小时）**，无状态、支持多实例 |
| 限流 | 登录 10/分、TTS·LLM 30/分、其余 300/分；配置 `REDIS_URL` 后为**全局分布式**计数，故障自动回退进程内 |
| 安全响应头 | `X-Content-Type-Options` / `X-Frame-Options: DENY` / `Referrer-Policy` / `Permissions-Policy` / `COOP` / 收敛 CSP（`/docs` 例外） |
| 上传校验 | 扩展名白名单 + 文件头魔数 + 图片尺寸上限（8000px / 40MP），纯标准库 |
| 审计 | `POST/PUT/PATCH/DELETE /api/admin/**` 写入 `sys_audit_log`（谁/何时/方法/路径/状态/IP） |
| 定时任务 | `app/main.py`（默认进程内）或 `worker.py`（多实例）；任务外层有 Redis 单跑锁，多实例不会重复执行 |
| 存储 | `local`（`static/uploads`）或 `oss`（SigV4 PUT，无 SDK 依赖；签名对齐 AWS 官方向量单测） |
| 测试 | `tests/` 45 个 unittest + `scripts/smoke_test.py` 56 项 + `.github/workflows/ci.yml` |

## 脚本（`scripts/`）

| 脚本 | 用途 |
|---|---|
| `smoke_test.py` | 端到端冒烟（56 项；三角色权限、只读接口、401/429 兜底） |
| `set_passwords.py` | 批量改种子账号口令（`--dry-run` / 自定义） |
| `backup_db.py` | 数据库备份（mysqldump + gzip，保留 14 份） |
| `kb_audit.py` | 知识库体检（结构 / 索引 / 语言配对 / 快照生命周期 / 覆盖率），`--out`、`--json` |
| `kb_ingest_batch.py` | 批量摄取 + 审核（`--files/--list/--diff/--check/--normalize/--approve/--reject`） |
| `kb_translate.py` | 中英双语页面补全（输出待审页面） |
| `kb_reindex.py` | 按类型 × 语言重建 `index.md`（`--dry-run` / `--apply`） |
| `kb_xref.py` | 关联引用治理（`--audit` / `--apply` / `--reverse`） |
| `kb_retrieval_check.py` | 知识库检索离线自检（不调用 LLM，秒级返回） |
| `kb_lint_baseline.py` | 固化 / 比对 Lint 基线（`--write` / `--check` / `--no-llm`），只报新增问题 |
| `kb_archive_ingest.py` | 归档旧采集快照到 `.archive/ingest/`（`--days` / `--dry-run`） |
| `gen_exam_questions.py` | 依知识库页面 LLM 出题（逐字落地校验 + 题干去重 + 幂等） |
| `import_kb_persons.py` | 知识库人物页导入人物库（中英双语 + 战役关联，幂等） |
| `import_kb_battles.py` | 知识库战例页导入战斗表（非路线战例 + 人物关联，V4 后可建 `node_id=NULL` 记录） |
| `gen_person_pinyin.py` | 由人物页 slug + `person_initials.json` 生成前端拼音索引（`--check` 可作门禁） |
| `crawl_once.py` | 手动触发一次素材采集 |

## 说明

- 知识库为 llm-wiki 模式（见《知识库Schema约定.md》）：`raw/` → LLM 摄取 → 待审 diff → 人工审核 → `wiki/`，`services/llm.py` 统一封装 LLM 调用；
- 知识库问答为**双通道检索**（`services/knowledge_wiki.py`）：LLM 依 `index.md` 定位 + 本地词法检索（BM25 简化打分，语料含 `wiki/` 与 `raw/`）兜底补齐；默认只引用 `wiki/` 权威层，可用 `KB_CITATION_SCOPE=wiki_raw` 放开并显式标注「未经审核」；
- **非路线战例**：`long_march_battle.node_id` 为可空（V4），红二/红四/红二十五军等不在中央红军路线图上的战例以 `node_id=NULL` 入库，靠 `battle_name_zh/en` 提供名称，前端按 `battle_id` 打开；这类战例不参与闯关关卡派生；
- 数据库结构变更使用 `sql/*.sql` 脚本（V1 建库 / V2 业务扩展 / V3 审计表 / V4 非路线战例），**未引入 alembic**；
- 多实例部署步骤见《部署与运维说明》第 7 节（Redis + OSS + `worker.py`）。
