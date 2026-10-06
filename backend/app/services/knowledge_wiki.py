"""llm-wiki 知识库工作流（摄取 / 问答 / Lint）。

实现依据：《红军长征足迹数字展系统-知识库Schema约定.md》
知识主体为 markdown 页面仓库（无向量库；知识库目录本身不是 git 仓库）。
- Query 工作流：读 index → LLM 定位候选页 → **本地词法检索兜底** → 钻取全文 →
  LLM 综合回答（附引用）；
- Ingest 工作流：见 :mod:`app.services.kb_review`（原始史料 → LLM 生成页面 →
  ``.pending/`` 快照 + unified diff → 管理员审核 → 合入 ``wiki/``）；
- Lint 工作流：见 :mod:`app.services.kb_lint`（结构检查 + LLM 矛盾检查）。

检索为何是「双通道」（LLM 定位 + 词法检索）：
index.md 的条目摘要只覆盖页面主题，页面里的**细节**（出发地、路线、时长、兵力、
伤亡数字等）不会出现在摘要中。仅靠「LLM 读目录挑页面」时，这类问题会被判定为
"没有相关页面"而直接返回未查询到，即使知识库里其实有依据（例如
``wiki/sources/party-history.zh.md``、``wiki/events/long_march.md``、
``raw/battles/ruijin.md`` 都写了"中央红军从瑞金出发"）。因此定位阶段叠加一路
纯 Python 的词法检索（BM25 简化打分，语料含 ``wiki/`` 与 ``raw/``，符合
Schema §8.1「只依据 raw/ 与 wiki 已有内容作答」），两路结果合并去重后再钻取全文。
"""

import json
import math
import re
from pathlib import Path

from app.config import settings
from app.services.llm import llm_client

# 知识库仓库根目录：优先绝对路径；相对路径以 backend/ 为基准
_BASE_DIR = Path(__file__).resolve().parents[2]  # backend/
if Path(settings.wiki_root).is_absolute():
    WIKI_ROOT = Path(settings.wiki_root).resolve()
else:
    WIKI_ROOT = (_BASE_DIR / settings.wiki_root).resolve()


def _safe_path(rel: str) -> Path | None:
    """把知识库内相对路径解析为绝对路径（限制在 WIKI_ROOT 内，防路径穿越）。

    越界或含 ``..`` 时返回 None。
    """
    rel = (rel or "").strip().replace("\\", "/").lstrip("/")
    if not rel or ".." in rel.split("/"):
        return None
    p = (WIKI_ROOT / rel).resolve()
    if WIKI_ROOT not in p.parents and p != WIKI_ROOT:
        return None
    return p


def _read_file(rel: str) -> str:
    """安全读取知识库内文件（限制在 WIKI_ROOT 内，防路径穿越）。"""
    p = _safe_path(rel)
    if p is None or not p.exists() or not p.is_file():
        return ""
    return p.read_text(encoding="utf-8")


def _write_file(rel: str, content: str) -> bool:
    """安全写入知识库内文件（限制在 WIKI_ROOT 内），父目录自动创建。

    仅用于审核通过后的合入、报告与日志落盘；摄取阶段一律写 ``.pending/`` 快照。
    """
    p = _safe_path(rel)
    if p is None:
        return False
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return True


def _append_file(rel: str, content: str) -> bool:
    """安全追加知识库内文件（append-only：log.md / crawl_log.md）。"""
    p = _safe_path(rel)
    if p is None:
        return False
    p.parent.mkdir(parents=True, exist_ok=True)
    prefix = ""
    if p.exists():
        old = p.read_text(encoding="utf-8")
        if old and not old.endswith("\n"):
            prefix = "\n"
    with open(p, "a", encoding="utf-8") as f:
        f.write(prefix + content)
    return True


def _parse_index(index_text: str) -> list[dict]:
    """解析 index.md 中的链接条目：标题 + 相对路径。"""
    entries = []
    for m in re.finditer(r"\[([^\]]+)\]\(([^)]+)\)", index_text):
        title, path = m.group(1), m.group(2)
        if path.endswith(".md"):
            entries.append({"title": title, "path": path})
    return entries


# ------------------------------------------------------------
# 检索参数
# ------------------------------------------------------------
CORPUS_DIRS = ("wiki", "raw")   # 知识库全部目录（wiki 权威层 + raw 原始史料）
MAX_LOCATE_PAGES = 5            # 送入 LLM 综合回答的候选页上限
MAX_SEARCH_HITS = 5             # 词法检索返回的候选页上限
AUTO_AUGMENT_BELOW = 3          # LLM 定位少于该数量时用词法检索补齐
MAX_INDEX_ENTRIES = 200         # 送给 LLM 的 index 条目上限
MAX_CATALOG_LINES = 200         # 送给 LLM 的语料清单行数上限
MAX_PAGE_CHARS = 8000           # 单页正文送入 LLM 的字数上限
MAX_CONTEXT_CHARS = 32000       # 候选页正文总字数上限（控制上下文与费用）
SCORE_TEXT_CHARS = 20000        # 单页参与词法打分的字数上限
MAX_QUERY_TERMS = 32            # 单次检索最多使用的查询词数
ALIAS_WEIGHT = 0.5              # 同义扩展词的权重折扣
BM25_K1, BM25_B = 1.5, 0.75

# 查询词中的虚词：含这些字的 n-gram 一律丢弃（"是哪里/的/多少"之类噪声词）
_QUERY_STOP_CHARS = frozenset("的是了吗呢么呀啊吧请问哪谁什怎")
# 领域同义扩展：命中组内任一写法时，把同组其它写法一并作为弱权重检索词
_QUERY_ALIASES: tuple[tuple[str, ...], ...] = (
    ("起点", "出发地", "出发", "长征源", "始发"),
    ("终点", "落脚点", "到达", "结束"),
    ("路线", "途经", "行程", "行军路线"),
    ("人数", "兵力", "规模"),
    ("伤亡", "牺牲", "损失", "减员"),
    ("意义", "作用", "影响", "地位"),
    ("原因", "背景", "为什么"),
    ("结果", "结局", "胜利"),
    ("会师", "会合"),
    ("时长", "历时", "多久"),
)

_FRONTMATTER_TITLE_RE = re.compile(r"^title\s*:\s*(.+)$", re.M)
_HEADING_RE = re.compile(r"^#{1,3}\s+(.+)$", re.M)


def _page_title(rel: str, text: str) -> str:
    """取页面标题：frontmatter ``title`` → 首个标题行 → 文件名。"""
    m = _FRONTMATTER_TITLE_RE.search(text[:2000])
    if m:
        title = m.group(1).strip().strip("\"'")
        if title:
            return title
    m = _HEADING_RE.search(text)
    if m:
        return m.group(1).strip()
    return Path(rel).name.rsplit(".", 1)[0].replace(".zh", "").replace(".en", "")


def citation_scope() -> str:
    """问答引用范围：``"wiki"``（默认，只引用经审核的权威层）或 ``"wiki_raw"``。

    由 ``settings.kb_citation_scope`` 控制；取值兼容 ``wiki+raw`` / ``all`` 等写法。
    """
    raw = str(getattr(settings, "kb_citation_scope", "wiki") or "wiki").strip().lower()
    return "wiki_raw" if raw in ("wiki_raw", "wiki+raw", "all", "wiki,raw") else "wiki"


def _load_corpus(dirs: tuple[str, ...] | None = None) -> list[dict]:
    """扫描指定目录下的全部 markdown，返回 ``[{path, title, text}]``。

    默认扫描 ``CORPUS_DIRS``（wiki + raw）；问答流程会按引用范围显式传入
    ``("wiki",)``（默认，仅权威层）或 ``("wiki", "raw")``（允许原始素材）。
    """
    docs: list[dict] = []
    for top in (dirs if dirs is not None else CORPUS_DIRS):
        base = WIKI_ROOT / top
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*.md")):
            if not p.is_file():
                continue
            try:
                text = p.read_text(encoding="utf-8")
            except OSError:
                continue
            rel = p.relative_to(WIKI_ROOT).as_posix()
            docs.append(
                {
                    "path": rel,
                    "title": _page_title(rel, text),
                    "text": text[:SCORE_TEXT_CHARS],
                }
            )
    return docs


def _query_terms(question: str) -> dict[str, float]:
    """抽取检索词与权重：中文 2~4 元 n-gram + 英文词 + 同义扩展。"""
    weights: dict[str, float] = {}
    for run in re.findall(r"[\u4e00-\u9fff]+", question or ""):
        for size in (2, 3, 4):
            for i in range(len(run) - size + 1):
                gram = run[i : i + size]
                if any(ch in _QUERY_STOP_CHARS for ch in gram):
                    continue
                weights.setdefault(gram, 1.0)
    for word in re.findall(r"[A-Za-z][A-Za-z0-9\-]{1,}", question or ""):
        weights.setdefault(word.lower(), 1.0)

    for group in _QUERY_ALIASES:
        if any(alias in question for alias in group):
            for alias in group:
                weights.setdefault(alias, ALIAS_WEIGHT)

    if len(weights) > MAX_QUERY_TERMS:
        # 词越长越具体：超量时优先保留长词
        keep = sorted(weights.items(), key=lambda kv: (-len(kv[0]), kv[0]))[:MAX_QUERY_TERMS]
        weights = dict(keep)
    return weights


def search_corpus(question: str, docs: list[dict], limit: int = MAX_SEARCH_HITS) -> list[dict]:
    """词法检索（BM25 简化打分）：返回 ``[{path, title, score, hits}]``（按分数降序）。

    打分只用「词频 + 逆文档频率 + 长度归一」，并对标题加权（标题重复计入词频），
    无需向量库与分词依赖；必须命中至少一个"有区分度"的词（df ≤ 35% 语料），
    否则纯靠高频词（如"长征"）命中的长文档会挤占候选位。
    """
    terms = _query_terms(question)
    if not terms or not docs:
        return []

    n_docs = len(docs)
    avg_len = max(1, sum(len(d["text"]) for d in docs) // n_docs)

    # 标题权重：标题文本重复计入，提高同名实体页的排名
    tf_map: dict[str, dict[str, int]] = {}
    for d in docs:
        text = d["text"]
        counts: dict[str, int] = {}
        for term in terms:
            n_tf = text.count(term)
            if n_tf:
                counts[term] = n_tf
        if counts and d["title"]:
            for term in list(counts):
                counts[term] += 2 * d["title"].count(term)
        tf_map[d["path"]] = counts

    df = {t: sum(1 for d in docs if t in tf_map[d["path"]]) for t in terms}
    idf = {
        t: math.log(1 + (n_docs - df[t] + 0.5) / (df[t] + 0.5))
        for t in terms
        if df[t] > 0
    }
    selective = {t for t in idf if df[t] <= max(2, int(0.35 * n_docs))}

    scored: list[dict] = []
    for d in docs:
        counts = tf_map[d["path"]]
        if not counts:
            continue
        dl = max(1, len(d["text"]))
        score = 0.0
        for term, tf in counts.items():
            if term not in idf:
                continue
            norm = (tf * (BM25_K1 + 1)) / (tf + BM25_K1 * (1 - BM25_B + BM25_B * dl / avg_len))
            score += terms[term] * idf[term] * norm
        if score <= 0:
            continue
        scored.append(
            {
                "path": d["path"],
                "title": d["title"],
                "score": round(score, 4),
                "hits": len(selective & set(counts)),
            }
        )

    scored.sort(key=lambda r: (-r["score"], r["path"]))
    picked = [r for r in scored if r["hits"]] or scored
    return picked[:limit]


def _parse_paths(content: str, known: set[str] | None = None) -> list[str]:
    """从 LLM 定位结果中提取**真实存在**的页面路径（容忍代码块、解释文字等非纯 JSON 输出）。

    :param known: 语料中真实存在的相对路径集合；非空时只返回其中的路径，
        避免把 LLM 编造/拼错的路径带进钻取阶段（旧实现会让它们静默变成空文档）。
    """
    candidates: list[str] = []
    # 优先解析 JSON 数组（容忍 ```json 代码块包裹）
    m = re.search(r"\[.*?\]", content, re.S)
    if m:
        try:
            data = json.loads(m.group(0))
            if isinstance(data, list):
                candidates = [str(x) for x in data if isinstance(x, str)]
        except json.JSONDecodeError:
            candidates = []
    # 兜底：直接抓取输出中的所有 .md 路径
    if not candidates:
        candidates = re.findall(r"[\w\-./]+\.md", content)

    known = known or set()
    result: list[str] = []
    for c in candidates:
        rel = _normalize_corpus_path(c, known)
        if rel and rel not in result:
            result.append(rel)
    return result[:MAX_LOCATE_PAGES]


def _normalize_corpus_path(raw: str, known: set[str]) -> str | None:
    """把 LLM 给出的路径归一化为语料内真实路径；无法确认时返回 None。"""
    p = (raw or "").strip().strip("`\"'").replace("\\", "/").lstrip("/")
    if p.startswith("./"):
        p = p[2:]
    if not p.endswith(".md") or ".." in p.split("/"):
        return None
    if not known:
        # 无语料清单（防御性兜底）：沿用"缺省补 wiki/ 前缀"的历史行为
        return p if p.startswith(("wiki/", "raw/")) else f"wiki/{p}"
    if p in known:
        return p
    if not p.startswith(("wiki/", "raw/")) and f"wiki/{p}" in known:
        return f"wiki/{p}"
    # 容忍 LLM 只给文件名：全库唯一同名文件时接受
    base = p.rsplit("/", 1)[-1]
    same = sorted(k for k in known if k.endswith("/" + base))
    return same[0] if len(same) == 1 else None


# ------------------------------------------------------------
# Query 工作流
# ------------------------------------------------------------
def _locator_system(scope: str) -> str:
    """定位器提示词。``scope="wiki"`` 时明确告知不得选用 raw/ 素材。"""
    tail = (
        "语料清单里只有 wiki/ 下的页面可选（raw/ 原始素材不参与检索）。"
        if scope == "wiki"
        else "raw/ 下的原始史料同样可以作为依据（但其结论未经审核，回答时会被要求注明）。"
    )
    return (
        "你是知识库索引定位器。给定知识库目录（index.md 条目 + 语料清单）与用户问题，"
        '输出最相关的页面路径 JSON 数组（最多 5 个，形如 ["wiki/battles/xxx.zh.md"]）。'
        "优先选择与问题语言一致的页面；问题涉及人名、地名、时间、数字等细节时，"
        "宁可多选 1~2 个可能相关的页面，也不要轻易输出空数组；"
        "index 摘要没写到的细节（出发地、路线、时长、兵力、伤亡等）要结合语料清单里的页面标题判断，"
        + tail
        + "确实没有任何相关页面时才输出 []。"
        "严格要求：只输出 JSON 数组本身，不要 markdown 代码块、不要解释文字、不要其他内容。"
    )


_LOCATOR_SYSTEM = _locator_system("wiki")

_ANSWER_SYSTEM = (
    "你是长征史料知识库助手。严格依据提供的知识库页面内容回答，禁止编造；"
    "回答语言与问题一致，回答正文中不要重复罗列页面路径；"
    "回答末尾另起一行输出机器可读的引用行：`CITATIONS: ` 后跟本次**实际作为依据引用**的"
    "页面路径（必须与上文 [页面: xxx] 给出的路径完全一致，多个用英文逗号分隔，该行不要有其它文字）；"
    "若提供的页面都与问题无关、无法据此作答，则只输出一行 NO_EVIDENCE，"
    "不要输出任何其它内容、不要输出 CITATIONS 行。"
)

# 无依据哨兵：候选页与问题无关时（如"今天天气怎么样"），避免把无关页面当成引用展示
NO_EVIDENCE = "NO_EVIDENCE"
NO_EVIDENCE_ANSWER = "史料中未查询到与问题相关的内容。"

_CITATIONS_RE = re.compile(r"^[ \t]*CITATIONS\s*[:：][ \t]*(.*)$", re.M)


def _locator_user(question: str, lang: str, entries: list[dict], corpus: list[dict]) -> str:
    """拼装定位阶段的上下文：index 条目 + 未收入 index 的语料清单。"""
    listed = {e["path"] for e in entries}
    extra = [f"- {d['path']} — {d['title']}" for d in corpus if d["path"] not in listed]
    blocks = [
        f"问题语言：{lang}",
        "index.md 目录条目：\n" + json.dumps(entries[:MAX_INDEX_ENTRIES], ensure_ascii=False),
    ]
    if extra:
        blocks.append(
            f"语料清单（共 {len(extra)} 个页面，可直接选用）：\n"
            + "\n".join(extra[:MAX_CATALOG_LINES])
        )
    blocks.append(f"问题：{question}")
    return "\n\n".join(blocks)


def _collect_context(paths: list[str]) -> list[dict]:
    """钻取候选页全文；单页与总量双重限长，避免超长史料撑爆上下文。"""
    docs: list[dict] = []
    total = 0
    for p in paths:
        text = _read_file(p)
        if not text:
            continue
        if len(text) > MAX_PAGE_CHARS:
            text = text[:MAX_PAGE_CHARS] + "\n…（本页过长，已截断）"
        if total + len(text) > MAX_CONTEXT_CHARS:
            remain = MAX_CONTEXT_CHARS - total
            if remain < 500:
                break
            text = text[:remain] + "\n…（上下文预算已满，已截断）"
        docs.append({"path": p, "content": text})
        total += len(text)
    return docs


def wiki_query(question: str, lang: str = "zh-CN") -> dict:
    """问答：读 index → LLM 定位 + 词法检索 → 钻取阅读 → 综合回答（附引用）。

    引用范围由 :func:`citation_scope` 决定：
    - ``wiki``（默认）：只在**经人工审核的 wiki/ 权威层**内检索与引用，
      raw/ 原始素材不参与，回答不会出现未审核内容的引用；
    - ``wiki_raw``：允许使用 raw/ 素材，此时引用会附带 ``raw_citations``
      与 ``scope``，前端据此标注「原始素材·未经审核」。
    """
    question = (question or "").strip()
    if not question:
        return {"answer": "请输入要查询的问题。", "citations": []}

    scope = citation_scope()
    corpus_dirs = CORPUS_DIRS if scope == "wiki_raw" else ("wiki",)
    corpus = _load_corpus(corpus_dirs)
    if not corpus:
        return {
            "answer": "知识库尚未初始化（wiki/ 与 raw/ 下均没有页面），请先执行摄取流程。",
            "citations": [],
        }
    known = {d["path"] for d in corpus}
    index = _read_file("index.md")
    entries = _parse_index(index)

    # 步骤 1：双通道定位候选页面
    # 通道 A：LLM 依据 index 目录 + 语料清单定位（index.md 缺失/为空时自动跳过）
    paths: list[str] = []
    llm_ready = True
    if entries:
        try:
            locate = llm_client.chat(
                _locator_system(scope), _locator_user(question, lang, entries, corpus), max_tokens=300
            )
            paths = _parse_paths(locate.content, known)
        except RuntimeError:
            llm_ready = False
        except Exception:
            # 定位阶段网络/服务端异常：不阻断问答，交由词法检索通道兜底
            pass
    # 通道 B：本地词法检索（兜底 + 补齐，覆盖"细节未写进 index 摘要"的问法）
    lexical = [r["path"] for r in search_corpus(question, corpus)]
    if len(paths) < AUTO_AUGMENT_BELOW:
        paths.extend(p for p in lexical if p not in paths)
    paths = paths[:MAX_LOCATE_PAGES]

    if not paths:
        if not llm_ready:
            return {
                "answer": "LLM 未配置，暂无法生成回答。请先设置 LLM_API_BASE / LLM_API_KEY / LLM_MODEL。",
                "citations": [],
            }
        return {
            "answer": "知识库（wiki 权威层）中未查询到与该问题相关的页面。" if scope == "wiki"
            else "史料中未查询到与问题相关的页面。",
            "citations": [],
        }

    # 步骤 2：钻取候选页面全文
    docs = _collect_context(paths)
    if not docs:
        return {"answer": "未能读取到候选页面内容。", "citations": []}

    # 步骤 3：LLM 综合回答，必须引用页面路径
    # raw/ 页面显式标注"原始素材"，并在提示里要求注明出处层级（未审核）
    has_raw = any(d["path"].startswith("raw/") for d in docs)
    pages_block = "\n\n---\n\n".join(
        f"[页面: {d['path']}{'（原始素材·未经审核）' if d['path'].startswith('raw/') else ''}]\n{d['content']}"
        for d in docs
    )
    raw_hint = (
        "\n注意：标注「原始素材·未经审核」的页面来自 raw/，是尚未加工/审核的采集材料；"
        "如果回答主要依据这些页面，请在回答**首行**注明「以下内容依据未审核的原始素材」，再给出正文。"
        if has_raw
        else ""
    )
    try:
        result = llm_client.chat(
            _ANSWER_SYSTEM, f"{pages_block}{raw_hint}\n\n问题：{question}", max_tokens=1600
        )
    except RuntimeError as e:
        return {"answer": f"LLM 调用失败：{e}", "citations": []}
    except Exception as e:  # 网络/超时/服务端错误：返回友好提示，不抛 500
        return {"answer": f"LLM 调用失败，请稍后重试：{e}", "citations": []}

    answer = (result.content or "").strip()
    if NO_EVIDENCE in answer:
        # 检索到的候选页与问题无关：不列出引用，避免"未查询到 + 一堆引用"的错位展示
        leftover = re.sub(r"^.*NO_EVIDENCE.*$", "", answer, flags=re.M).strip()
        return {"answer": leftover or NO_EVIDENCE_ANSWER, "citations": []}

    # 引用取"模型实际用到的页面"；CITATIONS 行缺失或无效时，
    # 退回到"回答正文中出现过路径的候选页"，最后才回退为全部候选页
    citations = [d["path"] for d in docs]
    picked: list[str] = []
    m = _CITATIONS_RE.search(answer)
    if m:
        used = {p.strip() for p in re.split(r"[,，、;；\s]+", m.group(1)) if p.strip()}
        picked = [d["path"] for d in docs if d["path"] in used]
        answer = _CITATIONS_RE.sub("", answer).strip()
    if not picked:
        picked = [d["path"] for d in docs if d["path"] in answer]
    if picked:
        citations = picked
    # raw/ 引用单独标出，供前端加「原始素材·未经审核」标记（合规可追溯）
    raw_citations = [c for c in citations if c.startswith("raw/")]
    return {
        "answer": answer,
        "citations": citations,
        "raw_citations": raw_citations,
        "scope": scope,
    }


# ------------------------------------------------------------
# Ingest 工作流（采集 → 生成/更新页面 → 人工审核 → 生效）
# ------------------------------------------------------------
def ingest_source(source_text: str, source_name: str) -> dict:
    """摄取：原始史料落盘 → LLM 生成/更新 wiki 页面 → 写入待审快照 → 输出变更清单。

    与 P2-9 人工审核流程对接：**绝不直接写 ``wiki/``**，页面先落在
    ``knowledge-base/.pending/<时间戳>/`` 快照目录，等待管理员审核 diff 后合入。
    带数据库会话的调用请使用 :func:`app.services.kb_review.create_review`。
    """
    # 延迟导入：kb_review 依赖本模块的 WIKI_ROOT/_read_file，避免循环导入
    from app.services.kb_review import create_review

    review = create_review(None, source_name=source_name, title=source_name, text=source_text)
    return {
        "pending_dir": review.pending_dir,
        "page_count": review.page_count,
        "summary": review.summary,
        "title": review.title,
        "status": review.status,
        "diff": review.diff_text,
    }


# ------------------------------------------------------------
# Lint 工作流（周期性健康检查）
# ------------------------------------------------------------
def lint_wiki(db=None, *, with_llm: bool = True) -> dict:
    """健康检查：页面矛盾 / 过期结论 / 孤儿页 / 缺失交叉引用。

    实现见 :mod:`app.services.kb_lint`（结构检查 + LLM 语义检查），此处仅作兼容转发。
    """
    from app.services.kb_lint import lint_wiki as _lint

    return _lint(db, with_llm=with_llm)
