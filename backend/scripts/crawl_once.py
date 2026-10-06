"""独立进程执行一次知识库爬取（P3-11：系统级定时任务入口）。

与 FastAPI 进程解耦：本脚本自行把 ``backend/`` 加入 ``sys.path``，可被 Windows 任务计划程序
（或任何计划任务系统）直接调用，不依赖服务是否在运行。

用法：
    cd backend
    .venv\\Scripts\\python.exe scripts\\crawl_once.py            # 真实抓取，追加写入 knowledge-base/raw
    .venv\\Scripts\\python.exe scripts\\crawl_once.py --dry-run  # 仅统计并打印将执行的动作，不联网、不写库
    .venv\\Scripts\\python.exe scripts\\crawl_once.py --json     # 结果以 JSON 输出（便于日志采集）

日志：``backend/logs/crawl_YYYYMMDD.log``（目录自动创建，UTF-8）。
退出码：0 成功（无 error 条目）；1 失败（异常或有 error 条目）。
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime
from pathlib import Path

# 自行加入 backend/ 到 sys.path，保证独立进程可直接 import app.*
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

LOG_DIR = BACKEND_DIR / "logs"


def _setup_logger() -> tuple[logging.Logger, Path]:
    """初始化日志：同时写文件与标准输出。"""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOG_DIR / f"crawl_{datetime.now():%Y%m%d}.log"
    logger = logging.getLogger("longmarch.crawl_once")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)
    return logger, log_file


def _dry_run_report(logger: logging.Logger) -> dict:
    """dry-run：只读取本地统计与待访问清单，不做任何网络请求与写入。"""
    from app.services.crawler import (
        DSWXYJY_LIST,
        JFJB_ARTICLES,
        KNOWLEDGE_BASE,
        _load_crawled_urls,
    )

    crawled = _load_crawled_urls()
    raw_dir = KNOWLEDGE_BASE / "raw"
    raw_files = list(raw_dir.rglob("*.md")) if raw_dir.exists() else []

    plan = [
        {"source": "中央党史和文献研究院", "type": "list_page", "url": DSWXYJY_LIST},
    ]
    plan += [
        {"source": "解放军报", "type": "article", "url": url, "title": title}
        for url, title in JFJB_ARTICLES
    ]

    logger.info("DRY-RUN：已登记 URL %d 条，raw 文件 %d 个", len(crawled), len(raw_files))
    for item in plan:
        logger.info("将访问：%s", item["url"])

    return {
        "mode": "dry-run",
        "knowledge_base": str(KNOWLEDGE_BASE),
        "crawled_urls": len(crawled),
        "raw_files": len(raw_files),
        "plan": plan,
        "note": "dry-run 不联网、不写库；真实执行请去掉 --dry-run",
    }


def run(dry_run: bool = False) -> tuple[dict, int]:
    """执行一次爬取，返回 ``(结果, 退出码)``。"""
    if dry_run:
        return _dry_run_report(logging.getLogger("longmarch.crawl_once")), 0

    from app.services.crawler import run_crawl

    result = run_crawl()
    errors = [
        item
        for items in result.values()
        for item in items
        if isinstance(item, dict) and item.get("status") == "error"
    ]
    result["errors"] = len(errors)
    return result, (1 if errors else 0)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="执行一次长征知识库爬取（独立进程）")
    parser.add_argument("--dry-run", action="store_true", help="只打印将执行的动作与本地统计，不联网")
    parser.add_argument("--json", action="store_true", help="结果以 JSON 格式打印")
    args = parser.parse_args(argv)

    logger, log_file = _setup_logger()
    started_at = datetime.now().isoformat(timespec="seconds")
    logger.info("爬取任务开始（mode=%s）", "dry-run" if args.dry_run else "live")

    try:
        result, code = run(args.dry_run)
    except Exception as exc:  # 任何异常都不应让计划任务静默失败
        logger.exception("爬取任务异常终止：%s", exc)
        payload = {"status": "error", "error": str(exc), "log": str(log_file)}
        print(json.dumps(payload, ensure_ascii=False) if args.json else f"爬取失败：{exc}")
        return 1

    finished_at = datetime.now().isoformat(timespec="seconds")
    payload = {
        "status": "ok" if code == 0 else "partial",
        "started_at": started_at,
        "finished_at": finished_at,
        "log": str(log_file),
        "result": result,
    }
    logger.info("爬取任务结束，退出码 %d，日志：%s", code, log_file)

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"爬取结束（退出码 {code}），日志：{log_file}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
