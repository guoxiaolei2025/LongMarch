"""数据库备份脚本（P0 可用性项）：mysqldump + gzip + 保留最近 N 份。

用法（在 backend/ 下，PowerShell）：
    .\\.venv\\Scripts\\python.exe scripts\\backup_db.py               # 备份到 backups/
    .\\.venv\\Scripts\\python.exe scripts\\backup_db.py --keep 30
    .\\.venv\\Scripts\\python.exe scripts\\backup_db.py --out D:\\bak

说明：
- 连接信息直接取自 ``.env`` 的 ``DATABASE_URL``，无需重复配置；
- 使用 ``--single-transaction``（InnoDB 一致性快照，不锁表）；
- 备份文件形如 ``long_march_20261018-120000.sql.gz``；
- 定期执行请挂到 Windows 任务计划程序（参考 ``register_daily_crawl.ps1`` 的写法）。
"""

from __future__ import annotations

import argparse
import gzip
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings  # noqa: E402

# 常见安装路径（Windows 安装器默认位置）
_CANDIDATES = [
    r"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqldump.exe",
    r"C:\Program Files\MySQL\MySQL Server 8.4\bin\mysqldump.exe",
    "mysqldump",
]


def _find_mysqldump() -> str:
    for c in _CANDIDATES:
        if c == "mysqldump":
            if shutil.which(c):
                return c
        elif Path(c).exists():
            return c
    raise SystemExit("未找到 mysqldump，请安装 MySQL 客户端或把其 bin 目录加入 PATH")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "backups"))
    ap.add_argument("--keep", type=int, default=14, help="保留最近 N 份（默认 14）")
    args = ap.parse_args()

    url = urlparse(settings.database_url.replace("mysql+pymysql://", "mysql://"))
    user = unquote(url.username or "root")
    password = unquote(url.password or "")
    host = url.hostname or "127.0.0.1"
    port = url.port or 3306
    dbname = (url.path or "/").lstrip("/") or "long_march"

    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)
    fname = outdir / f"long_march_{datetime.now():%Y%m%d-%H%M%S}.sql.gz"

    cmd = [
        _find_mysqldump(),
        f"--host={host}",
        f"--port={port}",
        f"--user={user}",
        f"--password={password}",
        "--single-transaction",
        "--routines",
        "--triggers",
        "--default-character-set=utf8mb4",
        "--set-gtid-purged=OFF",
        dbname,
    ]
    print("执行备份：", fname.name)
    with gzip.open(fname, "wb", compresslevel=6) as gz:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if proc.returncode != 0:
            gz.close()
            fname.unlink(missing_ok=True)
            print("备份失败：", proc.stderr.decode("utf-8", "ignore")[:300])
            return 1
        gz.write(proc.stdout)

    size_kb = round(fname.stat().st_size / 1024)
    print(f"完成：{fname}（{size_kb} KB）")

    # 保留最近 N 份
    olds = sorted(outdir.glob("long_march_*.sql.gz"), key=lambda p: p.stat().st_mtime, reverse=True)
    for p in olds[args.keep :]:
        p.unlink(missing_ok=True)
        print("清理旧备份：", p.name)
    print(f"当前保留 {min(len(olds), args.keep)} 份")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
