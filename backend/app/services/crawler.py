"""自动采集：从官方党史站点爬取长征相关素材，追加到 llm-wiki 知识库。
- 去重：已爬URL记录到 crawl_log.md，跳过重复
- 每篇文章单独md文件，便于管理
"""
import re
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

KNOWLEDGE_BASE = Path(__file__).resolve().parent.parent.parent / "knowledge-base"
CRAWL_LOG = KNOWLEDGE_BASE / "crawl_log.md"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; LongMarchBot/1.0; educational use)"}


def _load_crawled_urls() -> set:
    """从日志加载已爬过的URL。"""
    if not CRAWL_LOG.exists():
        return set()
    text = CRAWL_LOG.read_text(encoding="utf-8")
    return set(re.findall(r"https?://[^\s)]+", text))


def _save_crawl_log(url: str, title: str, chars: int, source: str):
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    with open(CRAWL_LOG, "a", encoding="utf-8") as f:
        f.write(f"- [{stamp}] {source}: {title} ({chars}字) {url}\n")


def _safe_filename(title: str) -> str:
    """标题转安全文件名。"""
    name = re.sub(r'[\\/:*?"<>|丨]', '_', title).strip()
    return name[:80] + ".md"


def _extract_article_body(html: str) -> str:
    """启发式提取正文：找最长的含段落的容器。"""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "table", "nav", "header", "footer"]):
        tag.decompose()
    best_text = ""
    best_len = 0
    for div in soup.find_all("div"):
        for t in div.select(".source, .author, .editor, .crumb"):
            t.decompose()
        paras = [p.get_text(strip=True) for p in div.find_all("p") if len(p.get_text(strip=True)) > 30]
        if len(paras) < 3:
            continue
        total = sum(len(p) for p in paras)
        if total > best_len:
            best_len = total
            best_text = "\n\n".join(paras)
    return best_text


def _extract_meta(html: str) -> dict:
    """提取作者和发布时间。"""
    soup = BeautifulSoup(html, "html.parser")
    author = ""
    pub_date = ""
    # 常见作者/日期选择器
    for sel in [".author", ".source", ".editor", ".byline", ".info", ".time", ".date"]:
        for el in soup.select(sel):
            t = el.get_text(strip=True)
            if not author and any(k in t for k in ["作者", "文：", "撰："]):
                # 去掉"作者："前缀
                m = re.search(r"作者[：:]\s*(.+)", t)
                author = m.group(1).strip() if m else t
            if not pub_date and re.search(r"20\d\d[-/年]\d{1,2}[-/月]\d{1,2}", t):
                pub_date = re.search(r"20\d\d[-/年]\d{1,2}[-/月]\d{1,2}[日]?", t).group()
    # 兜底：从整页文本找
    if not author:
        m = re.search(r"作者[：:]\s*([^\s<，。]+(?:\s+\S+)?)", soup.get_text())
        if m:
            author = m.group(1).strip()
    if not pub_date:
        m = re.search(r"(20\d\d[-/年]\d{1,2}[-/月]\d{1,2}[日]?)", soup.get_text())
        if m:
            pub_date = m.group(1)
    # 清理重复前缀
    author = re.sub(r"^作者[：:]\s*", "", author).strip()
    return {"author": author, "pub_date": pub_date}


def _save_single_article(out_dir: Path, title: str, url: str, body: str, source: str, meta: dict = None):
    """每篇文章单独保存为一个md文件。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    fname = _safe_filename(title)
    out_path = out_dir / fname
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    meta = meta or {}
    author_line = f"作者：{meta.get('author', '未知')}\n" if meta.get('author') else "作者：未知\n"
    date_line = f"发布时间：{meta.get('pub_date', '未知')}\n" if meta.get('pub_date') else "发布时间：未知\n"
    content = f"# {title}\n\n来源：{source}\n原文：{url}\n{author_line}{date_line}采集时间：{stamp}\n\n{body}\n"
    out_path.write_text(content, encoding="utf-8")
    return out_path


# ============ 中央党史研究院 ============
DSWXYJY_LIST = "https://www.dswxyjy.org.cn/GB/427167/"
DSWXYJY_DIR = KNOWLEDGE_BASE / "raw" / "events" / "dswxyjy"


def crawl_dswxyjy() -> list:
    """爬取中央党史研究院目录页下所有长征文章（去重）。"""
    results = []
    crawled = _load_crawled_urls()
    try:
        r = httpx.get(DSWXYJY_LIST, timeout=15, follow_redirects=True, headers=HEADERS)
        r.encoding = "utf-8"
        links = re.findall(r"href='(/n1/[^']+c427167[^']+\.html)'[^>]*>([^<]+)</a>", r.text)
        articles = [(urljoin(DSWXYJY_LIST, href), title.strip()) for href, title in links if title.strip()]
        ok = skip = 0
        for url, title in articles:
            if url in crawled:
                skip += 1
                results.append({"url": url, "title": title, "status": "skipped"})
                continue
            try:
                art = httpx.get(url, timeout=15, follow_redirects=True, headers=HEADERS)
                art.encoding = "utf-8"
                body = _extract_article_body(art.text)
                if len(body) < 200:
                    results.append({"url": url, "title": title, "status": "too_short"})
                    continue
                meta = _extract_meta(art.text)
                path = _save_single_article(DSWXYJY_DIR, title, url, body, "中央党史和文献研究院", meta)
                _save_crawl_log(url, title, len(body), "中央党史研究院")
                results.append({"url": url, "title": title, "status": "ok", "chars": len(body), "file": path.name})
                ok += 1
                time.sleep(0.3)
            except Exception as e:
                results.append({"url": url, "title": title, "status": "error", "error": str(e)[:60]})
        print(f"中央党史研究院: {ok} 新爬, {skip} 已跳过")
    except Exception as e:
        results.append({"url": DSWXYJY_LIST, "status": "error", "error": str(e)[:80]})
    return results


# ============ 解放军报 ============
JFJB_ARTICLES = [
    ("http://www.81.cn/js_208592/16455027.html", "长征副刊丨长征纪物（四则）"),
    ("http://www.81.mil.cn/yw_208727/16462670.html", "强军文化专刊·山河血脉丨金沙激流"),
    ("http://www.81.mil.cn/yw_208727/16486212.html", "长征副刊｜吴起的晨曦"),
    ("http://www.81.cn/yw_208727/16346275.html", "踏访红色热土于都，寻根励志长征源"),
]
JFJB_DIR = KNOWLEDGE_BASE / "raw" / "events" / "jfjb"


def crawl_jfjb() -> list:
    """爬取已知解放军报长征文章（去重）。"""
    results = []
    crawled = _load_crawled_urls()
    ok = skip = 0
    for url, title in JFJB_ARTICLES:
        if url in crawled:
            skip += 1
            results.append({"url": url, "title": title, "status": "skipped"})
            continue
        try:
            r = httpx.get(url, timeout=15, follow_redirects=True, headers=HEADERS)
            r.encoding = "utf-8"
            body = _extract_article_body(r.text)
            if len(body) < 200:
                results.append({"url": url, "title": title, "status": "too_short"})
                continue
            meta = _extract_meta(r.text)
            path = _save_single_article(JFJB_DIR, title, url, body, "解放军报", meta)
            _save_crawl_log(url, title, len(body), "解放军报")
            results.append({"url": url, "title": title, "status": "ok", "chars": len(body), "file": path.name})
            ok += 1
            time.sleep(0.3)
        except Exception as e:
            results.append({"url": url, "title": title, "status": "error", "error": str(e)[:60]})
    print(f"解放军报: {ok} 新爬, {skip} 已跳过")
    return results


# ============ 手动入库（已废弃：禁止绕过人工审核直写 wiki）============
def ingest(topic: str, title: str, content: str, source: str = "manual") -> dict:
    """【已废弃】直接追加到 ``wiki/`` 页面的旧通道。

    《知识库 Schema 约定》§8 要求所有页面变更必须经管理员审核 diff 后生效，
    该函数会绕过审核红线，故保留签名但直接拒绝调用。

    请改用：``POST /api/knowledge/ingest``（生成待审变更）
    或 ``app.services.kb_review.create_review``（后台 A07 审核通过后合入）。
    """
    raise RuntimeError(
        "crawler.ingest 已废弃：禁止绕过人工审核直接写入 wiki/；"
        "请调用 POST /api/knowledge/ingest 生成待审变更，经后台 A07 审核后合入"
    )


# ============ 总入口 ============
def run_crawl() -> dict:
    return {
        "dswxyjy": crawl_dswxyjy(),
        "jfjb": crawl_jfjb(),
    }
