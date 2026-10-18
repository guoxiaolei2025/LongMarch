# 红军长征足迹数字展系统 - API 接口清单

> 版本：V0.3 ｜ 更新：2026-10-18（新增 `/api/battle/by-id/{battle_id}`、限流/追踪/审计约定）
> 后端：FastAPI，默认 `http://localhost:8000`（Swagger：`/docs`）
> 前端：`frontend/src/api.ts` 为唯一客户端契约来源，本清单与其保持一致。

## 0 通用约定

| 项 | 约定 |
|---|---|
| 响应包装 | `{ "code": 0, "message": "ok", "data": ... }`；`code != 0` 视为业务失败 |
| 例外 | `POST /api/knowledge/query` 直接返回 `{answer, citations}`（不包装） |
| 鉴权 | 请求头 `Authorization: Bearer <JWT>`；JWT 为 HS256，载荷含 `sub`（用户ID）、`role`、`exp`（默认 12 小时） |
| 角色 | `1` 管理员、`2` 讲师、`3` 研学学习者 |
| 权限依赖 | `require_user` / `require_staff`（管理+讲师）/ `require_admin` |
| 语言 | 查询参数 `lang`，取值 `zh-CN` / `en-US`（默认 `zh-CN`） |
| 限流 | 登录 10 次/分、TTS·LLM 30 次/分、其余 300 次/分（按客户端 IP）；超限返回 **429** + `Retry-After`，响应体 `{detail, bucket, retry_after_seconds}` |
| 追踪 | 每个响应带 `X-Request-ID`（访问日志同 `rid=` 前缀，便于排查） |
| 审计 | `POST/PUT/PATCH/DELETE /api/admin/**` 自动写入 `sys_audit_log`（操作人/方法/路径/状态/IP） |
| 安全头 | `X-Content-Type-Options` / `X-Frame-Options: DENY` / `Referrer-Policy` / `Permissions-Policy` / `COOP` / CSP |
| 静态资源 | 后端挂载 `/static`（TTS 音频、上传素材）；前端挂载 `/videos`、`/subtitles`、`/bgm.mp3` |

---

## 1 认证 `/api/auth`

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| POST | `/register` | 公开 | 注册研学学习者；body `{username, password, nickname?}` → `{token, token_type, expires_in, user}` |
| POST | `/login` | 公开 | 登录；body `{username, password}` → 同上 |
| GET | `/me` | 登录 | 当前用户信息 |
| POST | `/change-password` | 登录 | body `{old_password, new_password}` |
| POST | `/logout` | 登录 | JWT 无状态，前端清除本地令牌即可 |
| GET | `/roles` | 公开 | 角色字典 `[{value,label}]` |

`user` 对象：`{id, username, nickname, role, role_name, enable, last_login_at}`

---

## 2 地图 `/api/map`

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/nodes?lang=` | 全部启用点位（按 `node_sort` 排序）：`id/node_type/node_sort/longitude/latitude/icon_key/name/brief` |

---

## 3 战斗详情 `/api/battle`

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/{node_id}?lang=` | 战斗完整详情：梗概/过程/意义/敌我兵力装备/起止日期 + `poems[]`(含 `audio_url`) + `images[]` + `movies[]`(含双语字幕地址) + `related_persons[]` |
| GET | `/by-id/{battle_id}?lang=` | **非路线战例**详情（`node_id` 为空，如红二/红四/红二十五军战例）：返回结构同上，另含 `name`（战例名）、`node_id=null`；人物页「参与战役」点击非路线战例时使用 |
| GET | `/{node_id}/images` | 关联历史配图（`resource_asset.asset_type=1`，已审核） |
| GET | `/{node_id}/movies` | 关联影视片段（`rel_type=3`，已审核；库中无数据时回退内置片段表） |
| GET | `/{node_id}/persons` | 关联人物 |
| POST | `/poem/{poem_id}/audio` | 生成/获取诗词独立音轨 → `{poem_id, audio_url, cached}` |
| POST | `/{node_id}/narrate-audio` | 生成/获取整段讲解音轨 → `{node_id, audio_url, cached}` |

> 路由顺序注意：`/by-id/...` 必须声明在 `/{node_id}` 之前，否则会被后者以 `node_id="by-id"` 匹配（422）。

---

## 4 人物 `/api/person`

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/list?lang=&keyword=&troop=&duty=&page=&page_size=` | 分页 + 可选关键词/职务/部队筛选 → `{list,total}`（前端人物专题已支持**搜索 + 长征部队筛选 + 拼音排序**，共 65 位） |
| GET | `/{person_id}?lang=` | 人物详情 + `battles[]`（关联战斗，可跳转地图；`node_id` 为 `null` 表示非路线战例，前端按 `id` 打开） |

---

## 5 答题研学 `/api/question`

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/list?lang=&battle_id=&level_key=&only_wrong=` | 已审核题目（**不含正确答案**） |
| POST | `/submit` | 单题作答 `{question_id,user_answer,user_id,lang,mode}` → `{is_right,correct_keys,explain,...}`，并写入 `user_exam_record` |
| GET | `/levels?lang=&user_id=` | 闯关关卡列表（按长征时间线派生）：`{key,sort,node_id,battle_id,title_zh,title_en,question_count,status,unlocked,best_score,total}` |
| POST | `/level/submit` | 整关提交 `{level_key,answers[],user_id,user_name?,lang}` → `{right,total,score,pass_score,passed,next_level_key,unlocked_next,all_passed,certificate}` |
| GET | `/wrongbook?lang=&user_id=&page=&page_size=` | 错题本（按最新一次作答判定） → `{list:[WrongItem],total}` |
| GET | `/stats?lang=&user_id=` | 学习统计：答题数/正确数/正确率/错题数/按题型/最近记录 |
| POST | `/certificate` | 签发研学电子证书 `{user_name,lang,mode,user_id}` → `Certificate` |
| GET | `/certificate/mine?lang=&user_id=` | 我的证书列表 |

### 5.1 闯关与判分口径（实现约定）

- **关卡派生**：以「存在已审核题目（`audit_status=1` 且 `battle_id` 非空）」的战斗为单位，按 `long_march_node.node_sort` 升序生成关卡，`key = battle-{node_id}`。当前数据共 7 关（湘江战役 → 激战腊子口），每关 2~3 题。
- **解锁规则**：首关默认解锁；其余关卡需前一关 `user_exam_progress.status = 2`（已通关）。未解锁时 `status` 一律呈现 0，对未解锁关卡提交返回 400。
- **判分**：正确答案集合为选项中 `is_correct=1` 的 key；用户答案按逗号/顿号/分号/竖线/空白拆分后去重排序，与正确集合相等即正确（兼容 `"AC"` 无分隔写法）。`/level/submit` 由**服务端重新判分**，不信任前端，只统计属于该关卡的题目、同题重复只计一次。
- **通过线**：`sys_config.exam.pass_score`（默认 80，可在后台 A09 调整）；`score = round(答对数 / 关卡题数 × 100)`。**注意**：现有数据每关仅 2~3 题，按 80% 通过线实际要求几乎全部答对；如需更宽松的闯关体验，请在后台 A09 下调通过分或为每关补充更多题目（A05）。
- **进度落库**：通过 → `status=2`、`best_score=max(历史, 本次答对数)`（best_score 为**答对题数**而非百分比）、首次通过写入 `passed_at`，并解锁下一关（写入 `status=1`）；未通过不会使已通关关卡退级。
- **证书**：全部关卡通关时自动签发（若已有 `mode=level` 证书则复用，不重复插入）；`POST /certificate` 为手动申请，可多次签发。`certificate.total_score` = 各关 `best_score` 之和，`total_questions` = 各关题数之和，`accuracy` 取自用户真实作答记录。

### 5.2 已知限制

- 答题类接口的用户身份取自请求参数 `user_id`（登录为 `u{id}`、游客为 `guest-xxx`），**未强制校验 Bearer 令牌归属**，因此仅具备"防刷新作弊"级别的基本约束，不适用于高价值积分场景。

`user_id` 约定：登录用户为 `u{id}`（由后端依令牌判定），游客为前端持久化的 `guest-xxxx`。

---

## 6 知识库 `/api/knowledge`

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/query` | 史实问答 `{question,lang}` → `{answer, citations, raw_citations, scope}`（**未包装**）；LLM 未配置时返回中文提示而不是报错 |

`/query` 的引用范围由环境变量 `KB_CITATION_SCOPE` 决定：

- `wiki`（默认）：只在 `wiki/` 权威层检索，`citations` 全部是已审核页面，`raw_citations` 恒为空；未命中时回答「知识库（wiki 权威层）中未查询到与该问题相关的页面。」
- `wiki_raw`：把 `raw/` 原始素材也纳入检索；命中 raw 时回答首行注明「以下内容依据未审核的原始素材」，`raw_citations` 列出这些 `raw/` 路径（前端据此加橙色「原始素材·未经审核」标记），`scope` 返回 `"wiki_raw"`。

| POST | `/ingest` | 手动提交素材 `{topic,title,content,source}` → 走**人工审核流程**：源文本落盘 `raw/ingest/`，生成待审页面快照与 diff，返回 `{status:"pending_review", review_id, page_count, pending_dir, summary}`；**不再直接写入 `wiki/`**（LLM 不可用时返回 503） |
| POST | `/crawl` | 触发一次自动采集（同步，返回抓取结果） |

> 审核红线：所有 `wiki/` 页面变更（含手动素材、LLM 摄取）都必须经管理员审核后生效；旧版 `crawler.ingest()` 直写通道已废弃并改为抛错，防止绕过审核。

---

## 7 语音 `/api/tts`

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| POST | `/speak` | 公开 | `{text, voice_type, lang}` → `audio/mpeg`；响应头 `X-Audio-Cache: hit/miss` |
| GET | `/cache/stats` | 管理/讲师 | `{files, bytes, max_files}` |
| POST | `/cache/cleanup` | 管理员 | `{max_files?}` → `{removed, kept, bytes_freed}`（LRU 清理） |

`voice_type` 取值（与前台「声音设置 → 音色」的三个场景一一对应）：

| 场景 | 男声 | 女声 | 中文音色 | 英文音色 |
|---|---|---|---|---|
| 战斗讲解 | `narrator_male` | `narrator` | YunjianNeural / XiaoxiaoNeural | GuyNeural / AriaNeural |
| 诗词朗诵 | `poem` | `poem_female` | YunjianNeural / XiaoxiaoNeural | GuyNeural / AriaNeural |
| 人物朗读 | `narrator_male` | `narrator` | 同上 | 同上 |

> 也可直接传完整 Edge 音色名（含 `Neural`）用于临时试听；未知值回退该语言的 `narrator`。

---

## 8 站点配置 `/api/site`

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/config` | 公开站点配置：`{name_zh,name_en,footer_zh,footer_en,pass_score,cert_title_zh,cert_title_en}`（读 `sys_config`，缺失用默认值） |

---

## 9 管理后台 `/api/admin`（管理员；标注处讲师亦可）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/dashboard` | 数据概览计数（管理/讲师） |
| GET | `/stats/exam?top=10` | 答题统计 + 高频错题（管理/讲师） |
| GET/POST | `/users`、`PATCH/DELETE /users/{id}` | 账号管理（保护最后一个管理员） |
| GET/PUT | `/config` | 系统配置 / 多语言文本维护 |
| GET/POST | `/nodes`、`PUT/DELETE /nodes/{id}` | 战斗节点（含多语言名称/简介） |
| GET/PUT | `/battles/{node_id}` | 战斗详情（中英双语，不存在则创建） |
| GET/POST | `/persons`、`PUT/DELETE /persons/{id}` | 人物档案（中英双语） |
| GET/POST | `/questions`、`PUT/DELETE /questions/{id}` | 题库（中英双语 + 选项） |
| PATCH | `/questions/{id}/audit` | 题目审核通过/驳回 |
| POST | `/questions/generate` | LLM 辅助出题**初稿**（只依据库中真实史料，必须人工复核后入库） |
| GET/POST | `/assets`、`PUT/DELETE /assets/{id}` | 素材资源库（图片/音频/视频 + 双语字幕地址） |
| PATCH | `/assets/{id}/audit` | 素材审核 |
| POST | `/upload` | 上传素材（base64 JSON：`{filename, content_base64, ...}`） |
| GET/POST | `/knowledge/tasks` | 采集任务；`run_ingest=true` 时执行 LLM 摄取并生成待审核变更 |
| GET | `/knowledge/reviews`、`/knowledge/reviews/{id}` | 待审核变更列表 / 详情（含 unified diff） |
| POST | `/knowledge/reviews/{id}/approve` \| `/reject` | 审核通过（合入 wiki + 更新 index/log + **将 frontmatter `audit_status` 翻转为 approved**）/ 驳回（快照移入 `.rejected`） |
| POST | `/knowledge/lint?with_llm=true` | 史实校验 Lint（结构检查 + LLM 矛盾分析；`with_llm=false` 只跑结构检查，同步返回） |

> 审核保真说明：审核界面展示的 diff 为 LLM 原始快照（`audit_status: pending`），合入时仅把该项翻转为 `approved`，其余内容逐字节一致。

---

## 10 健康检查

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/health` | `{status, app, version}` |
