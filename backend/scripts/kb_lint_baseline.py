"""知识库 Lint 基线（P1 项）：把当前 Lint 结果固化为基线，之后只报告"新增问题"。

背景：LLM 语义检查逐次结果有波动（同一库可能 0 项 ↔ 15 项），无法当作稳定门禁。
做法：记录每条问题的指纹（级别+类型+页面），下次运行时只显示基线之外的条目。

用法（在 backend/ 下）：
    .\\.venv\\Scripts\\python.exe scripts\\kb_lint_baseline.py --write    # 固化当前结果为基线
    .\\.venv\\Scripts\\python.exe scripts\\kb_lint_baseline.py --check    # 只报新增（CI 用）
    .\\.venv\\Scripts\\python.exe scripts\\kb_lint_baseline.py --no-llm   # 只做结构检查

基线文件：``knowledge-base/lint_baseline.json``
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services import kb_lint  # noqa: E402

BACKEND = Path(__file__).resolve().parent.parent
BASELINE = BACKEND / "knowledge-base" / "lint_baseline.json"


def fingerprint(issue: dict) -> str:
    level = issue.get("level") or issue.get("kind") or "?"
    kind = issue.get("kind") or "?"
    page = issue.get("page") or issue.get("path") or "?"
    return f"{level}|{kind}|{page}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="把当前结果写为基线")
    ap.add_argument("--check", action="store_true", help="只报基线外的新增问题")
    ap.add_argument("--no-llm", action="store_true", help="跳过 LLM 语义检查（更快、更稳定）")
    args = ap.parse_args()

    report = kb_lint.lint_wiki(with_llm=not args.no_llm)
    issues = report.get("issues") or []
    prints = sorted({fingerprint(i) for i in issues})
    summary = report.get("summary")
    print(f"summary: {summary}")
    print(f"问题指纹 {len(prints)} 条")

    if args.write:
        BASELINE.write_text(
            json.dumps({"generated_at": __import__("datetime").date.today().isoformat(), "fingerprints": prints}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"已写入基线：{BASELINE.relative_to(BACKEND).as_posix()}")
        return 0

    if args.check:
        if not BASELINE.exists():
            print("无基线文件，请先执行 --write")
            return 2
        base = set(json.loads(BASELINE.read_text(encoding="utf-8")).get("fingerprints", []))
        new = [p for p in prints if p not in base]
        gone = [p for p in base if p not in prints]
        print(f"新增 {len(new)} 条；已消除 {len(gone)} 条")
        for p in new:
            print("  +", p)
        for p in gone:
            print("  -", p)
        return 0 if not new else 1

    for p in prints:
        print("  ", p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
