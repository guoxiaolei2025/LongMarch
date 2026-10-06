"""知识库页面双语补全（中文页 → en-US 页）。

背景：llm-wiki 约定每个知识页有 ``.zh.md`` / ``.en.md`` 配对（Schema §4），
而摄取流程按素材语言只生成中文页；本脚本用 LLM 把中文页逐页译成英文页，
写入**同一位置**（待审快照或 wiki/），保持结构、链接与 frontmatter 约定。

用法：
    cd backend
    # 1) 给待审快照补英文页（审核通过后一起合入）
    .\\.venv\\Scripts\\python.exe scripts\\kb_translate.py --pending 5
    # 2) 给 wiki/ 里所有缺英文配对的中文页补齐
    .\\.venv\\Scripts\\python.exe scripts\\kb_translate.py --fill-wiki
    # 3) 只处理某个文件
    .\\.venv\\Scripts\\python.exe scripts\\kb_translate.py --file wiki/events/ruijin-departure.zh.md

约定（脚本强制，不依赖 LLM 自觉）：
    * 输出文件名：``x.zh.md`` → ``x.en.md``；已存在则跳过（除非 --force）；
    * frontmatter：lang 改为 en-US、lang_alt 指向中文页、title 用译名，id/sources/tags 保留；
    * 正文中的相对链接保持不变（同名不同语言后缀，目录结构一致）。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import SessionLocal  # noqa: E402
from app.models.knowledge import KnowledgeReview  # noqa: E402
from app.services.knowledge_wiki import WIKI_ROOT  # noqa: E402
from app.services.llm import llm_client  # noqa: E402

SYSTEM = (
    "你是党史史料的专业译者。把给定的中文 Markdown 知识页译成**英文**，用于同一知识库的英文版。"
    "要求：\n"
    "1) 忠实原文，不增加、不删减事实；人名地名机构名用通行的英文译名（如 Mao Zedong / Zunyi Conference / "
    "the Red Army / the Long March），日期数字照抄；\n"
    "2) 保持 Markdown 结构（标题层级、列表、加粗）与**所有链接的路径不变**"
    "（链接里是文件名，不要翻译、不要改动目录；脚本会把 zh 后缀换成 en）；\n"
    "3) **第一行**先输出中文 frontmatter 里 tags 的英文译法，格式固定为："
    "`TAGS_EN: tag1, tag2, tag3`（术语用通行译法，如 长征=Long March、人物=figures）；"
    "第二行起为正文；\n"
    "4) 不要输出 frontmatter（脚本会自行生成），只输出 TAGS_EN 行 + 正文；\n"
    "5) 不要输出任何解释、不要用代码块包裹。"
)

TAGS_RE = re.compile(r"^TAGS_EN\s*[:：]\s*(.+)$", re.M)
LINK_RE = re.compile(r"\]\(([^)\s]+)\.zh\.md\)")

FM_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.S)


def parse_page(text: str) -> tuple[dict, list[str], str]:
    m = FM_RE.match(text)
    if not m:
        return {}, [], text
    lines = m.group(1).splitlines()
    meta: dict = {}
    for line in lines:
        if ":" in line and not line.strip().startswith("#"):
            k, _, v = line.partition(":")
            meta[k.strip()] = v.strip()
    return meta, lines, text[m.end():]


def title_en_from_body(body: str) -> str:
    for line in body.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return ""


def build_en_page(zh_path: Path, zh_text: str, body_en: str, tags_en: str | None = None) -> str:
    meta, lines, _ = parse_page(zh_text)
    stem = zh_path.name.replace(".zh.md", "")
    title = title_en_from_body(body_en) or meta.get("title", stem)
    out_lines = []
    for line in lines:
        key = line.partition(":")[0].strip()
        if key == "lang":
            out_lines.append("lang: en-US")
        elif key == "lang_alt":
            out_lines.append(f"lang_alt: wiki/{zh_path.parent.name}/{zh_path.name}")
        elif key == "title":
            out_lines.append(f"title: {title}")
        elif key == "tags" and tags_en:
            out_lines.append(f"tags: [{tags_en}]")
        elif key == "audit_status":
            out_lines.append("audit_status: pending")
        else:
            out_lines.append(line)
    if not any(ln.startswith("lang_alt") for ln in out_lines):
        out_lines.append(f"lang_alt: wiki/{zh_path.parent.name}/{zh_path.name}")
    body_en = body_en.strip()
    if not body_en.startswith("# "):
        body_en = f"# {title}\n\n{body_en}"
    # 英文页的站内链接指向对应英文页（与既有页面约定一致）
    body_en = LINK_RE.sub(r"](\1.en.md)", body_en)
    return "---\n" + "\n".join(out_lines) + "\n---\n\n" + body_en + "\n"


def translate_file(zh_path: Path, force: bool = False) -> str:
    en_path = zh_path.with_name(zh_path.name.replace(".zh.md", ".en.md"))
    if en_path.exists() and not force:
        return f"跳过（已存在）：{en_path.name}"
    zh_text = zh_path.read_text(encoding="utf-8")
    _, _, body = parse_page(zh_text)
    result = llm_client.chat(SYSTEM, body.strip(), max_tokens=4000)
    content = (result.content or "").strip()
    tags_en = None
    m = TAGS_RE.search(content)
    if m:
        tags_en = m.group(1).strip()
        content = TAGS_RE.sub("", content, count=1).strip()
    en_text = build_en_page(zh_path, zh_text, content, tags_en)
    en_path.write_text(en_text, encoding="utf-8")
    return f"生成：{en_path.name}（{len(en_text)} 字符{'，含英文 tags' if tags_en else ''}）"


def collect_targets(args: argparse.Namespace) -> list[Path]:
    targets: list[Path] = []
    if args.pending is not None:
        db = SessionLocal()
        try:
            r = db.get(KnowledgeReview, args.pending)
            if r is None:
                raise SystemExit(f"[错误] 找不到审阅 {args.pending}")
            snap = WIKI_ROOT / (r.pending_dir or "")
        finally:
            db.close()
        if not snap.exists():
            raise SystemExit(f"[错误] 快照目录不存在：{snap}")
        targets = [
            p for p in sorted(snap.rglob("*.zh.md"))
        ]
    elif args.fill_wiki:
        wiki = WIKI_ROOT / "wiki"
        for p in sorted(wiki.rglob("*.zh.md")):
            if not p.with_name(p.name.replace(".zh.md", ".en.md")).exists():
                targets.append(p)
    elif args.file:
        p = Path(args.file)
        if not p.is_absolute():
            p = (WIKI_ROOT / p) if (WIKI_ROOT / p).exists() else (BACKEND_DIR / p)
        if not p.exists():
            raise SystemExit(f"[错误] 文件不存在：{args.file}")
        targets = [p]
    return targets


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="知识库中文页 → 英文页")
    g = parser.add_mutually_exclusive_group(required=True)
    g.add_argument("--pending", type=int, metavar="REVIEW_ID", help="为指定待审快照补英文页")
    g.add_argument("--fill-wiki", action="store_true", help="为 wiki/ 中所有缺英文配对的中文页补齐")
    g.add_argument("--file", help="只处理指定中文页")
    parser.add_argument("--force", action="store_true", help="已存在英文页时覆盖")
    args = parser.parse_args(argv)

    targets = collect_targets(args)
    if not targets:
        print("（没有需要翻译的中文页）")
        return 0
    print(f"[翻译] 待处理 {len(targets)} 个中文页")
    ok = fail = 0
    for p in targets:
        try:
            print("  " + translate_file(p, force=args.force))
            ok += 1
        except Exception as e:  # 单页失败不影响其余
            print(f"  失败：{p.name} — {e}")
            fail += 1
    print(f"\n完成：成功 {ok} / 失败 {fail}")
    return 1 if fail and not ok else 0


if __name__ == "__main__":
    raise SystemExit(main())
