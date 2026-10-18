"""归档知识库采集快照（P1 项）：把 raw/ingest/ 下的旧快照移到 .archive/ingest/。

背景：``raw/ingest/`` 是采集器每次落盘的原文快照，随运行时间累积；
知识库主体（``wiki/``）不受影响，但目录会越来越吵。本脚本按天数归档。

用法（在 backend/ 下）：
    .\\.venv\\Scripts\\python.exe scripts\\kb_archive_ingest.py              # 归档 >30 天
    .\\.venv\\Scripts\\python.exe scripts\\kb_archive_ingest.py --days 7
    .\\.venv\\Scripts\\python.exe scripts\\kb_archive_ingest.py --dry-run
"""

from __future__ import annotations

import argparse
import shutil
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
SRC = BACKEND / "knowledge-base" / "raw" / "ingest"
DST = BACKEND / "knowledge-base" / ".archive" / "ingest"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=30, help="归档早于 N 天的快照（默认 30）")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if not SRC.exists():
        print("raw/ingest 不存在，无需归档")
        return 0

    cutoff = time.time() - args.days * 86400
    files = [p for p in SRC.rglob("*") if p.is_file()]
    old = [p for p in files if p.stat().st_mtime < cutoff]
    print(f"raw/ingest 共 {len(files)} 个文件，早于 {args.days} 天的 {len(old)} 个")

    if args.dry_run:
        for p in old[:10]:
            print("  将归档：", p.relative_to(BACKEND).as_posix())
        return 0

    DST.mkdir(parents=True, exist_ok=True)
    moved = 0
    for p in old:
        target = DST / p.relative_to(SRC)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(p), str(target))
        moved += 1
    # 清理空目录
    for d in sorted((d for d in SRC.rglob("*") if d.is_dir()), reverse=True):
        if not any(d.iterdir()):
            d.rmdir()
    print(f"已归档 {moved} 个文件 → {DST.relative_to(BACKEND).as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
