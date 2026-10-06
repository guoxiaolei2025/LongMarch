"""知识库「摄取 → 人工审核 → 生效」批量操作工具（P2-9 治理流程的命令行入口）。

用途：把 raw/ 下的高价值素材批量送进待审区（生成页面快照 + unified diff），
人工审阅/修订快照后一键合入 wiki/ —— 全程留痕（knowledge_review 表 + log.md）。

安全约束（与产品后台一致）：
  * 生成阶段只写 ``knowledge-base/.pending/<id>/`` 与数据库，**绝不直接写 wiki/**；
  * 只有 ``--approve`` 才把快照复制进 wiki/（并把 frontmatter 的 audit_status 翻为 approved）；
  * ``--reject`` 把快照移入 ``.rejected/`` 保留审计轨迹。

用法：
    cd backend
    # 1) 批量摄取（可多文件合并为一次审阅；LLM 单次最多产出 6 个页面）
    .\\.venv\\Scripts\\python.exe scripts\\kb_ingest_batch.py --title "人物传记摄取（周恩来/朱德/彭德怀）" ^
        knowledge-base/raw/persons/周恩来.md knowledge-base/raw/persons/朱德.md knowledge-base/raw/persons/彭德怀.md
    # 2) 查看待审列表 / 某个审阅的 diff
    .\\.venv\\Scripts\\python.exe scripts\\kb_ingest_batch.py --list
    .\\.venv\\Scripts\\python.exe scripts\\kb_ingest_batch.py --diff 7
    # 3) 通过 / 驳回
    .\\.venv\\Scripts\\python.exe scripts\\kb_ingest_batch.py --approve 7 --reviewer 运维 --note "已核对无编造"
    .\\.venv\\Scripts\\python.exe scripts\\kb_ingest_batch.py --reject 8 --note "与权威史料冲突，退回"
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import SessionLocal  # noqa: E402
from app.models.knowledge import KnowledgeReview  # noqa: E402
from app.services import kb_review  # noqa: E402
from app.services.knowledge_wiki import WIKI_ROOT  # noqa: E402

STATUS_TEXT = {0: "待审核", 1: "已通过", 2: "已驳回"}


def resolve_raw(arg: str) -> Path:
    """把命令行给的路径解析为绝对路径（相对 backend/ 或 knowledge-base/ 均可）。"""
    p = Path(arg)
    candidates = [p, BACKEND_DIR / p, WIKI_ROOT / p, WIKI_ROOT / "raw" / p]
    for c in candidates:
        if c.is_file():
            return c.resolve()
    raise SystemExit(f"[错误] 找不到素材文件：{arg}")


def build_source_text(files: list[Path]) -> str:
    """把多份素材拼成一次摄取的输入（用显式分隔标记，便于 LLM 分页取材）。"""
    blocks = []
    for f in files:
        rel = f.relative_to(WIKI_ROOT).as_posix() if str(f).startswith(str(WIKI_ROOT)) else f.name
        blocks.append(f"===== 素材文件：{rel} =====\n\n{f.read_text(encoding='utf-8').strip()}\n")
    return "\n\n".join(blocks)


def cmd_create(args: argparse.Namespace) -> int:
    files = [resolve_raw(a) for a in args.files]
    text = build_source_text(files)
    print(f"[摄取] {len(files)} 份素材，合计 {len(text)} 字")
    for f in files:
        print(f"        - {f.relative_to(WIKI_ROOT).as_posix()}  ({f.stat().st_size} bytes)")
    db = SessionLocal()
    try:
        review = kb_review.create_review(
            db,
            source_name=", ".join(f.stem for f in files)[:200],
            title=args.title or f"批量摄取（{len(files)} 份素材）",
            text=text,
        )
        print(f"\n[待审] review_id={review.id}  页面数={review.page_count}  快照={review.pending_dir}")
        print(f"       摘要：{review.summary}")
        snap = WIKI_ROOT / (review.pending_dir or "")
        if snap.exists():
            for f in sorted(snap.rglob("*.md")):
                print(f"       - {f.relative_to(snap).as_posix()}  ({f.stat().st_size} bytes)")
        print(f"\n下一步：审阅 diff → python scripts/kb_ingest_batch.py --diff {review.id}")
        print(f"       通过 → --approve {review.id} ；驳回 → --reject {review.id} --note \"理由\"")
        return 0
    finally:
        db.close()


def cmd_list(_: argparse.Namespace) -> int:
    db = SessionLocal()
    try:
        rows = (
            db.query(KnowledgeReview)
            .filter(KnowledgeReview.is_deleted == 0)
            .order_by(KnowledgeReview.id.desc())
            .limit(50)
            .all()
        )
        if not rows:
            print("（暂无审阅记录）")
            return 0
        print(f"{'ID':>4}  {'状态':<6} {'页面':>4}  {'标题':<34} 审核人/备注")
        for r in rows:
            note = (r.review_note or "")[:24]
            print(f"{r.id:>4}  {STATUS_TEXT.get(r.status, r.status):<6} {r.page_count:>4}  {(r.title or '')[:34]:<34} {r.reviewer or '-'} {note}")
        return 0
    finally:
        db.close()


def _load(db, review_id: int) -> KnowledgeReview:
    r = db.get(KnowledgeReview, review_id)
    if r is None or r.is_deleted:
        raise SystemExit(f"[错误] 找不到审阅记录 {review_id}")
    return r


def cmd_diff(review_id: int) -> int:
    db = SessionLocal()
    try:
        r = _load(db, review_id)
        print(f"# review {r.id}｜{STATUS_TEXT.get(r.status)}｜{r.title}")
        print(f"# 摘要：{r.summary}")
        print(f"# 快照：{r.pending_dir}")
        print("#" + "-" * 70)
        print(r.diff_text or "（无 diff）")
        return 0
    finally:
        db.close()


def cmd_approve(review_id: int, reviewer: str, note: str | None) -> int:
    db = SessionLocal()
    try:
        r = _load(db, review_id)
        r = kb_review.approve_review(db, r, reviewer=reviewer, note=note)
        print(f"[已通过] review {r.id}：{r.page_count} 个页面已合入 wiki/（audit_status → approved）")
        print("         index.md 已补齐新页面条目，log.md 已追加 ingest 记录")
        return 0
    finally:
        db.close()


def cmd_reject(review_id: int, reviewer: str, note: str | None) -> int:
    db = SessionLocal()
    try:
        r = _load(db, review_id)
        r = kb_review.reject_review(db, r, reviewer=reviewer, note=note)
        print(f"[已驳回] review {r.id}，快照已移入 .rejected/（保留审计轨迹）")
        return 0
    finally:
        db.close()


def cmd_check(review_id: int) -> int:
    """对待审快照做结构与链接体检（不读 LLM、不改文件），便于批量审阅时不逐页通读。"""
    import re

    db = SessionLocal()
    try:
        r = _load(db, review_id)
        snap = WIKI_ROOT / (r.pending_dir or "")
        if not snap.exists():
            raise SystemExit(f"[错误] 快照目录不存在：{snap}")

        pages = sorted(snap.rglob("*.md"))
        snap_files = {p.relative_to(snap).as_posix() for p in pages}
        wiki_files = {p.relative_to(WIKI_ROOT).as_posix() for p in (WIKI_ROOT / "wiki").rglob("*.md")}
        required = ["type", "id", "title", "lang", "sources", "updated", "audit_status"]
        bad_markers = ["TODO", "待补", "占位", "PLACEHOLDER", "Lorem"]
        total_issues = 0

        print(f"# review {r.id}｜{r.title}｜{len(pages)} 个页面")
        print(f"{'页面':<48} {'类型':<8} {'语言':<6} {'字数':>5} {'链接':<6} 备注")
        for f in pages:
            rel = f.relative_to(snap).as_posix()  # wiki/xxx/yyy.zh.md
            text = f.read_text(encoding="utf-8")
            m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
            meta: dict = {}
            if m:
                for line in m.group(1).splitlines():
                    if ":" in line and not line.strip().startswith("#"):
                        k, _, v = line.partition(":")
                        meta[k.strip()] = v.strip()
                body = text[m.end():]
            else:
                body = text

            notes = []
            missing = [k for k in required if k not in meta]
            if missing:
                notes.append(f"缺字段{missing}")
            stem = f.name.split(".")[0]
            if meta.get("id") and meta["id"] != stem:
                notes.append(f"id≠文件名({meta['id']})")

            # 中英配对：同 id 的另一语言页面（快照内或已在 wiki/）
            lang = meta.get("lang", "?")
            if lang == "zh-CN":
                partner_name = f.name.replace(".zh.md", ".en.md")
            elif lang == "en-US":
                partner_name = f.name.replace(".en.md", ".zh.md")
            else:
                partner_name = ""
            if partner_name:
                partner_rel_wiki = f"wiki/{Path(rel).parent.name}/{partner_name}"
                if partner_name not in snap_files and partner_rel_wiki not in wiki_files:
                    notes.append(f"缺英文配对{partner_name}" if lang == "zh-CN" else f"缺中文配对{partner_name}")

            for mk in bad_markers:
                if mk in body:
                    notes.append(f"含占位标记「{mk}」")
            if len(body.strip()) < 200:
                notes.append(f"正文过短({len(body.strip())})")

            # 链接按「合入后的位置」解析：wiki/<父目录>/<页面>
            merged_dir = WIKI_ROOT / "wiki" / Path(rel).parent.relative_to("wiki") if str(Path(rel).parent).startswith("wiki") else WIKI_ROOT / "wiki"
            broken = []
            for target in re.findall(r"\[[^\]]*\]\(([^)]+)\)", body):
                t = target.split("#")[0].strip()
                if not t or t.startswith(("http://", "https://", "mailto:")):
                    continue
                resolved = (merged_dir / t).resolve()
                # raw/ 素材的出处引用（如 ../../raw/persons/x.md）只要文件存在即视为有效
                if WIKI_ROOT in resolved.parents and resolved.exists():
                    continue
                try:
                    relr = resolved.relative_to(WIKI_ROOT).as_posix()
                except ValueError:
                    broken.append(t)
                    continue
                if relr not in wiki_files and Path(relr).name not in {Path(s).name for s in snap_files}:
                    broken.append(t)
            if broken:
                notes.append(f"断链{broken[:3]}")
            link_state = "OK" if not broken else "断链"
            total_issues += len(notes)
            print(
                f"{rel[:48]:<48} {meta.get('type','-'):<8} {lang:<6} {len(body.strip()):>5} {link_state:<6} {'; '.join(notes)}"
            )

        new_pages = [s for s in snap_files if s not in wiki_files]
        upd_pages = [s for s in snap_files if s in wiki_files]
        print(f"\n新增页面 {len(new_pages)} 个：{', '.join(sorted(new_pages)) or '（无）'}")
        print(f"更新页面 {len(upd_pages)} 个：{', '.join(sorted(upd_pages)) or '（无）'}")
        print(f"体检结论：{'通过' if total_issues == 0 else f'发现 {total_issues} 处待修'}（快照目录 {snap}）")
        return 0
    finally:
        db.close()


def cmd_normalize(review_id: int) -> int:
    """规范化待审快照（不改语义，只统一约定）：

    * ``updated`` 统一为今天（LLM 常照抄素材日期）；
    * ``sources`` 中误加的 ``wiki/`` 前缀去掉（约定：wiki 内引用不带 wiki/ 前缀）；
    * 中文页缺 ``lang_alt`` 时补上（指向对应英文页）；
    * 文件末尾统一单个换行。
    """
    import re
    from datetime import date

    db = SessionLocal()
    try:
        r = _load(db, review_id)
        snap = WIKI_ROOT / (r.pending_dir or "")
        if not snap.exists():
            raise SystemExit(f"[错误] 快照目录不存在：{snap}")
        today = date.today().isoformat()
        changed = 0
        for f in sorted(snap.rglob("*.md")):
            text = f.read_text(encoding="utf-8")
            original = text
            text = re.sub(r"^updated:.*$", f"updated: {today}", text, count=1, flags=re.M)
            text = re.sub(r"wiki/(sources/)", r"\1", text)

            # raw/ 素材的出处引用统一为纯文本路径（与既有页面约定一致：wiki 页互链接，raw 只作溯源），
            # 并把多级上跳（../../raw/...）规整为 raw/... 便于阅读
            def _plain_raw(m):
                target = m.group(2)
                cleaned = re.sub(r"^(?:\.\./)+", "", target.replace("\\", "/"))
                return cleaned if cleaned.startswith("raw/") else f"raw/{cleaned}"

            text = re.sub(r"\[([^\]]*)\]\(([^)]*?\braw/[^)]+)\)", _plain_raw, text)
            if "lang: zh-CN" in text and "lang_alt:" not in text:
                en_name = f.name.replace(".zh.md", ".en.md")
                text = text.replace(
                    "lang: zh-CN\n", f"lang: zh-CN\nlang_alt: wiki/{f.parent.name}/{en_name}\n", 1
                )
            text = text.rstrip() + "\n"
            if text != original:
                f.write_text(text, encoding="utf-8")
                changed += 1
        print(f"[规范化] review {review_id}：{changed} 个页面已统一（updated={today}、sources 前缀、lang_alt、行尾）")
        return 0
    finally:
        db.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="知识库摄取/审核命令行工具")
    g = parser.add_mutually_exclusive_group(required=True)
    g.add_argument("--files", nargs="+", help="要摄取的素材文件（可多个，合并为一次审阅）")
    g.add_argument("--list", action="store_true", help="列出审阅记录")
    g.add_argument("--diff", type=int, metavar="ID", help="查看指定审阅的 unified diff")
    g.add_argument("--check", type=int, metavar="ID", help="对指定审阅的快照做结构/链接体检")
    g.add_argument("--normalize", type=int, metavar="ID", help="规范化快照（日期/前缀/lang_alt/行尾）")
    g.add_argument("--approve", type=int, metavar="ID", help="通过指定审阅（合入 wiki/）")
    g.add_argument("--reject", type=int, metavar="ID", help="驳回指定审阅")
    parser.add_argument("--title", help="本次摄取主题（写入审阅记录与 log.md）")
    parser.add_argument("--reviewer", default="运维", help="审核人（默认：运维）")
    parser.add_argument("--note", help="审核备注 / 驳回理由")
    args = parser.parse_args(argv)

    if args.files:
        return cmd_create(args)
    if args.list:
        return cmd_list(args)
    if args.diff is not None:
        return cmd_diff(args.diff)
    if args.check is not None:
        return cmd_check(args.check)
    if args.normalize is not None:
        return cmd_normalize(args.normalize)
    if args.approve is not None:
        return cmd_approve(args.approve, args.reviewer, args.note)
    if args.reject is not None:
        return cmd_reject(args.reject, args.reviewer, args.note)
    parser.error("请指定操作")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
