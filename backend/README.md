# 红军长征足迹数字展系统 - 后端骨架（FastAPI）

> 技术栈：Python 3.11+ / FastAPI / SQLAlchemy 2.0 / MySQL 8.0 / PyMySQL
> 关联：`../init_schema.sql`（建库）、`../seed_data.sql`（种子数据）、《数据库设计文档》

## 目录结构

```
backend/
├── app/
│   ├── main.py          # FastAPI 入口（CORS、路由注册、健康检查）
│   ├── config.py        # 配置（pydantic-settings，读取 .env）
│   ├── database.py      # SQLAlchemy 引擎 / 会话 / Base
│   ├── core/            # 安全、依赖（预留）
│   ├── models/          # ORM 模型（16 张表，与数据库设计文档一致）
│   ├── schemas/         # Pydantic 请求/响应模型
│   ├── routers/         # 路由：auth / map / battle / person / question / knowledge
│   └── services/        # 业务逻辑：llm 封装、llm-wiki 摄取/问答/lint
├── requirements.txt
├── .env.example         # 配置样例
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
- 健康检查：http://localhost:8000/health
- 接口文档（Swagger）：http://localhost:8000/docs

## 接口速览（前缀 /api）

| 路由 | Method | 说明 |
| --- | --- | --- |
| /api/map/nodes | GET | 地图点位列表（lang 参数切换中英） |
| /api/battle/{nodeId} | GET | 战斗详情（含多语言） |
| /api/person/list | GET | 人物列表（分页/筛选/搜索） |
| /api/person/{personId} | GET | 人物详情 |
| /api/question/list | GET | 战斗关联题目 |
| /api/question/submit | POST | 提交答题 |
| /api/knowledge/query | POST | LLM 知识库问答（llm-wiki 模式） |
| /api/auth/login | POST | 管理员登录（预留） |

## 说明

- 骨架已含 16 张表的 ORM 模型与基础只读接口，业务逻辑按模块在 `services/` 扩展；
- 知识库为 llm-wiki 模式（见《知识库Schema约定.md》），`services/llm.py` 为 LLM 调用统一封装；
- 知识库问答为**双通道检索**（`services/knowledge_wiki.py`）：LLM 依 `index.md` 定位 + 本地词法
  检索（BM25 简化打分，语料含 `wiki/` 与 `raw/`）兜底补齐，避免页面内细节（出发地、路线、
  时长、兵力、伤亡等）未被索引摘要覆盖时漏检；离线自检：
  `.\.venv\Scripts\python.exe scripts\kb_retrieval_check.py`（不调用 LLM，秒级返回）；
- 迁移工具 Alembic 可按需接入（当前以 `init_schema.sql` 为建库依据）。
