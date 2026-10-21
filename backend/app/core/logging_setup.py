"""统一日志配置：控制台 + 文件（``backend/logs/uvicorn.err.log``，按大小轮转）。

背景：``start.bat`` 用独立 cmd 窗口启动后端，日志只存在于窗口里，窗口一关就丢失，
事后无法追溯（如 edge-tts 403 导致的语音合成失败）。这里在应用启动时给 root logger
挂一个 ``RotatingFileHandler``，并把 uvicorn 系列 logger 交给 root 统一处理，
使访问日志、业务日志与异常堆栈同时落盘。
"""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

# 日志目录/文件：backend/logs/uvicorn.err.log（与 start.bat 时代的日志命名保持一致）
LOG_DIR = Path(__file__).resolve().parent.parent.parent / "logs"
LOG_FILE = LOG_DIR / "uvicorn.err.log"

MAX_BYTES = 10 * 1024 * 1024  # 单文件 10MB
BACKUP_COUNT = 5              # 最多保留 5 个历史文件
LOG_FORMAT = "%(asctime)s %(levelname)s [%(name)s] %(message)s"

_configured = False


def setup_logging(level: int = logging.INFO) -> Path:
    """给 root logger 追加文件轮转 handler，并让 uvicorn 日志一并落盘。

    - 幂等：重复调用不会重复添加 handler；
    - ``uvicorn`` / ``uvicorn.error`` / ``uvicorn.access`` 的自身 handler 会被清空并
      改为向上传播，避免同一条日志在控制台打印两次；
    - 返回日志文件绝对路径，便于启动日志提示。

    注意：``uvicorn --reload`` 会父子进程同时写同一文件，本项目启动脚本不带 reload；
    如需热重载，请改用 ``logs`` 目录下的轮转文件排查或临时关闭文件日志。
    """
    global _configured

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    root.setLevel(level)

    if not _configured:
        handler = RotatingFileHandler(
            LOG_FILE, maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT, encoding="utf-8"
        )
        handler.setFormatter(logging.Formatter(LOG_FORMAT))
        root.addHandler(handler)

        # uvicorn 默认给 access/error 配了独立 handler 且 access 不向上传播，
        # 这里统一交给 root（控制台 handler + 上面的文件 handler），保证不重不漏。
        for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
            lg = logging.getLogger(name)
            lg.handlers.clear()
            lg.setLevel(level)
            lg.propagate = True

        _configured = True

    return LOG_FILE
