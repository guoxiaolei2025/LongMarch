# 红军长征足迹数字展系统 - 后端（FastAPI）

> 技术栈：Python 3.11+ / FastAPI / SQLAlchemy 2.0 / MySQL 8.0 / PyMySQL
> 关联：`../init_schema.sql`（建库）、`../seed_data.sql`（种子数据）、《数据库设计文档》

## 目录结构

```
backend/
├── app/
│   ├── main.py          # FastAPI 入口（CORS、路由注册、健康检查、进程内 APScheduler 定时任务）
│   ├── config.py        # 配置（pydantic-settings，读取 .env）
│   ├── database.py      # SQLAlchemy 引擎 / 会话 / Base
│   ├── core/            # 安全（标准库 PBKDF2-SHA256 + HS256 JWT）与依赖
│   ├── models/          # ORM 模型（21 张表，与数据库设计文档一致）
│   ├── schemas/         # Pydantic 请求 / 响应模型
│   ├── routers/         # 路由（10 个）：auth / site / map / battle / person / exam / knowledge / tts / admin / admin_knowledge
│   └── services/        # 业务逻辑：llm、knowledge_wiki（双通道检索）、kb_review（审核）、kb_lint（校验）、tts、storage、exam 等
├── scripts/             # 运维 / 治理脚本（见下）
├── knowledge-base/      # llm-wiki 知识库（wiki 178 页 + raw 82 份 + 审核快照 .pending/.approved/.rejected）
├── static/              # 上传素材与生成的音频（挂载于 /static）
├── requirements.txt
├── .env.example
└── README.md
```

## 快速启动

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
copy .env.example .env          # 修改数据库连接等配置
uvicorn app.main:app --reload --port 8000
```

启动后访问：
- 健康检查：http://127.0.0.1:8000/health
- 接口文档（Swagger）：http://127.0.0.1:8000/docs

## 接口分组（注册见 `app/main.py`）

| 前缀 | 说明 |
|---|---|
| `/api/auth` | 登录 / 注册 / 当前用户 / 修改密码（三角色 JWT） |
| `/api/site` | 站点配置（站名、页脚等） |
| `/api/map` | 地图点位列表（`lang` 切换中英） |
| `/api/battle` | 战斗详情、关联诗词、素材关联（含 TTS 音轨地址） |
| `/api/person` | 人物列表（分页；返回生卒 / 籍贯 / 职务 / 部队，供前端检索）与人物详情（生平 / 长征事迹 / 历史评价 / 关联战役） |
| `/api/question` | 答题研学：`/list`、`/submit`、`/levels`、`/level/submit`、`/wrongbook`、`/stats`、`/certificate`、`/certificate/mine` |
| `/api/knowledge` | 知识库问答（返回答案 + 引用页面 + `scope`）、检索自检 |
| `/api/tts` | 语音合成 `/speak`、缓存统计 `/cache/stats`、缓存清理 `/cache/cleanup` |
| `/api/admin` | 管理后台：节点 / 人物 / 题库 / 素材 / 统计 / 配置；知识库任务与审核（任务、`/reviews`、approve / reject / lint） |

## 脚本（`scripts/`）

| 脚本 | 用途 |
|---|---|
| `smoke_test.py` | 端到端冒烟（56 项；覆盖三角色权限、各只读接口与 401 兜底） |
| `kb_audit.py` | 知识库体检（结构 / 索引 / 语言配对 / 快照生命周期 / 覆盖率），`--out`、`--json` |
| `kb_ingest_batch.py` | 批量摄取 + 审核（`--files/--list/--diff/--check/--normalize/--approve/--reject`） |
| `kb_translate.py` | 中英双语页面补全（输出待审页面） |
| `kb_reindex.py` | 按类型 × 语言重建 `index.md`（`--dry-run` / `--apply`） |
| `kb_xref.py` | 关联引用治理（`--audit` / `--apply` / `--reverse`） |
| `kb_retrieval_check.py` | 知识库检索离线自检（不调用 LLM，秒级返回） |
| `gen_exam_questions.py` | 依知识库页面 LLM 出题（逐字落地校验 + 题干去重 + 幂等） |
| `import_kb_persons.py` | 知识库人物页导入人物库（中英双语 + 战役关联，幂等） |
| `crawl_once.py` | 手动触发一次素材采集 |

## 说明

- 知识库为 llm-wiki 模式（见《知识库Schema约定.md》）：`raw/` → LLM 摄取 → 待审 diff → 人工审核 → `wiki/`，`services/llm.py` 统一封装 LLM 调用；
- 知识库问答为**双通道检索**（`services/knowledge_wiki.py`）：LLM 依 `index.md` 定位 + 本地词法检索（BM25 简化打分，语料含 `wiki/` 与 `raw/`）兜底补齐，避免页面内细节（出发地、路线、时长、兵力、伤亡等）未被索引摘要覆盖时漏检；默认只引用 `wiki/` 权威层，可用 `KB_CITATION_SCOPE=wiki_raw` 放开并显式标注「未经审核」；
- 定时任务：进程内 APScheduler（每日 03:00 知识库采集、04:00 清理 TTS 缓存）；多实例部署需将任务移出进程并接入 Redis（见《部署与运维说明》第 7 节）；
- 迁移工具 Alembic 可按需接入（当前以 `init_schema.sql` 为建库依据）。
