"""一键修改种子账号口令（P0 安全项）。

用法（在 backend/ 下，PowerShell）：
    .\\.venv\\Scripts\\python.exe scripts\\set_passwords.py            # 使用默认强口令
    .\\.venv\\Scripts\\python.exe scripts\\set_passwords.py --dry-run  # 只看将改哪些账号
    .\\.venv\\Scripts\\python.exe scripts\\set_passwords.py --admin xxx --teacher yyy --learner zzz

说明：
- 仅修改 ``admin`` / ``teacher`` / ``learner`` 三个种子账号；
- 幂等：口令已相同则跳过（不重复写库）；
- 修改后请同步更新《部署与运维说明》中的记录，并提醒使用者首次登录后自行改密。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import text  # noqa: E402

from app.core.security import hash_password, verify_password  # noqa: E402
from app.database import SessionLocal  # noqa: E402

DEFAULTS = {
    "admin": "Lm@Admin#2026",
    "teacher": "Lm@Teach#2026",
    "learner": "Lm@Learn#2026",
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--admin")
    ap.add_argument("--teacher")
    ap.add_argument("--learner")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    targets = {
        "admin": args.admin or DEFAULTS["admin"],
        "teacher": args.teacher or DEFAULTS["teacher"],
        "learner": args.learner or DEFAULTS["learner"],
    }

    db = SessionLocal()
    changed, skipped, missing = [], [], []
    try:
        for username, password in targets.items():
            row = db.execute(
                text("select id, password_hash from sys_user where username = :u"), {"u": username}
            ).fetchone()
            if row is None:
                missing.append(username)
                continue
            if verify_password(password, row[1]):
                skipped.append(username)
                continue
            if not args.dry_run:
                db.execute(
                    text("update sys_user set password_hash = :h where id = :i"),
                    {"h": hash_password(password), "i": row[0]},
                )
            changed.append(username)
        if not args.dry_run:
            db.commit()
    finally:
        db.close()

    print(f"{'[dry-run] ' if args.dry_run else ''}已修改 {len(changed)} 个：{changed}")
    print(f"已是该口令跳过 {len(skipped)} 个：{skipped}")
    if missing:
        print(f"账号不存在：{missing}")
    if changed and not args.dry_run:
        print("\n新口令（务必转告使用者并尽快改密）：")
        for u in changed:
            print(f"  {u} / {targets[u]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
