"""极简 Redis 客户端（纯标准库实现，不引入 redis 依赖）。

用途（多实例化 P1-11）：
- 分布式限流计数（INCR + EXPIRE）；
- 定时任务单跑锁（SET NX PX）；
- 探活（PING）。

只实现本项目用得到的命令：PING / GET / SET(NX, PX) / DEL / INCR / EXPIRE / TTL。
连接失败时抛 ``RedisUnavailable``，调用方据此回退到进程内实现。
"""

from __future__ import annotations

import socket
import threading
import time
from urllib.parse import urlparse


class RedisUnavailable(RuntimeError):
    """无法连接 Redis（调用方应回退到单实例实现）。"""


class RedisClient:
    """最小 RESP 客户端：单连接 + 互斥锁，断线自动重连。"""

    def __init__(self, url: str, *, timeout: float = 2.0) -> None:
        parsed = urlparse(url)
        if parsed.scheme not in ("redis", "rediss"):
            raise RedisUnavailable(f"不支持的 Redis URL：{url}")
        self._host = parsed.hostname or "127.0.0.1"
        self._port = parsed.port or 6379
        self._db = int((parsed.path or "/0").lstrip("/") or 0)
        self._password = parsed.password
        self._timeout = timeout
        self._sock: socket.socket | None = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ 连接
    def _connect(self) -> socket.socket:
        try:
            sock = socket.create_connection((self._host, self._port), timeout=self._timeout)
            sock.settimeout(self._timeout)
        except OSError as exc:  # 连接失败 → 交由调用方回退
            raise RedisUnavailable(str(exc)) from exc
        if self._password:
            self._send(sock, "AUTH", self._password)
            self._read_reply(self._file(sock))
        if self._db:
            self._send(sock, "SELECT", str(self._db))
            self._read_reply(self._file(sock))
        return sock

    def _file(self, sock: socket.socket):
        return sock.makefile("rb")

    @property
    def sock(self) -> socket.socket:
        if self._sock is None:
            self._sock = self._connect()
        return self._sock

    def close(self) -> None:
        with self._lock:
            if self._sock is not None:
                try:
                    self._sock.close()
                finally:
                    self._sock = None

    # ------------------------------------------------------------------ 协议
    @staticmethod
    def _encode(*args: str) -> bytes:
        out = [f"*{len(args)}\r\n".encode()]
        for arg in args:
            data = str(arg).encode()
            out.append(f"${len(data)}\r\n".encode() + data + b"\r\n")
        return b"".join(out)

    def _send(self, sock: socket.socket, *args: str) -> None:
        sock.sendall(self._encode(*args))

    @staticmethod
    def _read_reply(fp) -> object:
        line = fp.readline()
        if not line:
            raise RedisUnavailable("Redis 连接已关闭")
        prefix, payload = line[:1], line[1:-2]
        if prefix == b"+":
            return payload.decode()
        if prefix == b"-":
            raise RedisUnavailable(f"Redis 错误：{payload.decode(errors='replace')}")
        if prefix == b":":
            return int(payload)
        if prefix == b"$":
            length = int(payload)
            if length < 0:
                return None
            data = fp.read(length + 2)
            return data[:-2].decode(errors="replace")
        if prefix == b"*":
            count = int(payload)
            if count < 0:
                return None
            return [RedisClient._read_reply(fp) for _ in range(count)]
        raise RedisUnavailable(f"无法解析的 Redis 响应：{line!r}")

    def _command(self, *args: str) -> object:
        with self._lock:
            try:
                sock = self.sock
                self._send(sock, *args)
                return self._read_reply(self._file(sock))
            except (OSError, RedisUnavailable):
                # 断线重连一次；仍失败则回退
                self.close()
                try:
                    sock = self.sock
                    self._send(sock, *args)
                    return self._read_reply(self._file(sock))
                except (OSError, RedisUnavailable) as exc:
                    self.close()
                    raise RedisUnavailable(str(exc)) from exc

    # ------------------------------------------------------------------ 命令
    def ping(self) -> bool:
        try:
            return self._command("PING") in ("PONG", b"PONG")
        except RedisUnavailable:
            return False

    def get(self, key: str) -> str | None:
        value = self._command("GET", key)
        return value if isinstance(value, str) else None

    def set_nx_px(self, key: str, value: str, ttl_ms: int) -> bool:
        """SET key value NX PX ttl —— 成功（抢到锁）返回 True。"""
        reply = self._command("SET", key, value, "NX", "PX", str(int(ttl_ms)))
        return reply in ("OK", b"OK")

    def incr_with_ttl(self, key: str, ttl_seconds: int) -> int:
        """自增并保证有过期时间（固定窗口计数）。"""
        count = self._command("INCR", key)
        if isinstance(count, int) and count == 1:
            self._command("EXPIRE", key, str(int(ttl_seconds)))
        return count if isinstance(count, int) else 0

    def delete(self, key: str) -> int:
        reply = self._command("DEL", key)
        return reply if isinstance(reply, int) else 0

    def ttl(self, key: str) -> int:
        reply = self._command("TTL", key)
        return reply if isinstance(reply, int) else -1

    def wait_until_ready(self, attempts: int = 5, delay: float = 0.2) -> bool:
        for _ in range(attempts):
            if self.ping():
                return True
            time.sleep(delay)
        return False


_client_cache: dict[str, RedisClient] = {}
_cache_lock = threading.Lock()


def get_redis(url: str | None = None) -> RedisClient | None:
    """按配置取共享客户端；未配置 REDIS_URL 时返回 None（单实例模式）。"""
    from app.config import settings

    target = url if url is not None else settings.redis_url
    if not target:
        return None
    with _cache_lock:
        client = _client_cache.get(target)
        if client is None:
            client = RedisClient(target)
            _client_cache[target] = client
        return client
