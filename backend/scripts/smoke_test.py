"""端到端接口冒烟测试（对运行中的后端执行，覆盖 V0.2 全部主要端点）。

用法（先启动后端）：
    cd backend
    .\\.venv\\Scripts\\python.exe -m uvicorn app.main:app --port 8000
    # 另开一个终端
    .\\.venv\\Scripts\\python.exe scripts\\smoke_test.py
    .\\.venv\\Scripts\\python.exe scripts\\smoke_test.py --base http://127.0.0.1:8000

说明：
- 只做只读探测（GET / 只读 POST），不会修改业务数据；LLM 相关端点默认跳过（--with-llm 开启）。
- 退出码 0 表示全部通过，1 表示存在失败项。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

import httpx

# 种子账号口令（P0 已从弱口令改为强口令；可用环境变量覆盖，便于 CI/不同环境）
ADMIN_USER = os.getenv("SMOKE_ADMIN_USER", "admin")
ADMIN_PASS = os.getenv("SMOKE_ADMIN_PASS", "Lm@Admin#2026")
TEACHER_USER = os.getenv("SMOKE_TEACHER_USER", "teacher")
TEACHER_PASS = os.getenv("SMOKE_TEACHER_PASS", "Lm@Teach#2026")
LEARNER_USER = os.getenv("SMOKE_LEARNER_USER", "learner")
LEARNER_PASS = os.getenv("SMOKE_LEARNER_PASS", "Lm@Learn#2026")

results: list[tuple[str, str, str]] = []


def record(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, "PASS" if ok else "FAIL", detail))


def check_json(client: httpx.Client, name: str, method: str, url: str, *, expect: str = "ok", **kw) -> Any:
    """请求并校验统一响应包装；返回 data。"""
    try:
        resp = client.request(method, url, **kw)
    except Exception as exc:  # 网络层错误
        record(name, False, f"请求异常：{type(exc).__name__} {exc}")
        return None
    if resp.status_code != 200:
        record(name, False, f"HTTP {resp.status_code}: {resp.text[:120]}")
        return None
    try:
        body = resp.json()
    except ValueError:
        record(name, False, "响应不是 JSON")
        return None
    if expect == "raw":
        record(name, True, "raw ok")
        return body
    if body.get("code") != 0:
        record(name, False, f"code={body.get('code')} message={body.get('message')}")
        return None
    data = body.get("data")
    size = len(json.dumps(data, ensure_ascii=False)) if data is not None else 0
    record(name, True, f"{size} bytes")
    return data


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--with-llm", action="store_true", help="同时测试 LLM 问答与 Lint（较慢）")
    args = parser.parse_args()

    with httpx.Client(base_url=args.base, timeout=120.0) as client:
        # ---------- 基础 ----------
        try:
            health = client.get("/health")
            record("GET /health", health.status_code == 200, health.text[:80])
        except Exception as exc:
            record("GET /health", False, f"后端未启动？{exc}")
            print_results()
            return 1

        # ---------- 认证 ----------
        login = check_json(
            client, "POST /api/auth/login", "POST", "/api/auth/login",
            json={"username": ADMIN_USER, "password": ADMIN_PASS},
        )
        token = (login or {}).get("token", "")
        auth = {"Authorization": f"Bearer {token}"}
        check_json(client, "GET /api/auth/me", "GET", "/api/auth/me", headers=auth)
        check_json(client, "GET /api/auth/roles", "GET", "/api/auth/roles")
        bad = client.post("/api/auth/login", json={"username": ADMIN_USER, "password": "wrong"})
        record("登录失败返回 401", bad.status_code == 401, f"HTTP {bad.status_code}")

        # ---------- 站点配置 / 地图 / 战斗 ----------
        check_json(client, "GET /api/site/config", "GET", "/api/site/config")
        nodes = check_json(client, "GET /api/map/nodes?lang=zh-CN", "GET", "/api/map/nodes", params={"lang": "zh-CN"}) or []
        check_json(client, "GET /api/map/nodes?lang=en-US", "GET", "/api/map/nodes", params={"lang": "en-US"})

        battle_nodes = [n for n in nodes if n.get("node_type") == 2]
        if battle_nodes:
            nid = battle_nodes[0]["id"]
            detail = check_json(client, f"GET /api/battle/{nid}", "GET", f"/api/battle/{nid}", params={"lang": "zh-CN"}) or {}
            for field in ("images", "movies", "related_persons", "poems"):
                record(f"战斗详情含 {field} 字段", field in detail, f"{len(detail.get(field) or [])} 条")
            check_json(client, f"GET /api/battle/{nid}/images", "GET", f"/api/battle/{nid}/images")
            movies = check_json(client, f"GET /api/battle/{nid}/movies", "GET", f"/api/battle/{nid}/movies") or {}
            ms = movies.get("movies") or []
            record("影片片段含字幕地址", bool(ms) and bool(ms[0].get("subtitle_zh_url")), str(ms[0].get("subtitle_zh_url") if ms else "无片段"))
            check_json(client, f"GET /api/battle/{nid}/persons", "GET", f"/api/battle/{nid}/persons")
            check_json(client, f"GET /api/battle/{nid}?lang=en-US", "GET", f"/api/battle/{nid}", params={"lang": "en-US"})

        # ---------- 人物 ----------
        check_json(client, "GET /api/person/list", "GET", "/api/person/list", params={"lang": "zh-CN", "page_size": 100})
        check_json(
            client, "GET /api/person/list?keyword=", "GET", "/api/person/list",
            params={"lang": "zh-CN", "keyword": "毛", "page_size": 100},
        )
        pdetail = check_json(client, "GET /api/person/1", "GET", "/api/person/1", params={"lang": "zh-CN"}) or {}
        record("人物详情含关联战役", "battles" in pdetail, f"{len(pdetail.get('battles') or [])} 场")

        # ---------- 答题研学 ----------
        qs = check_json(client, "GET /api/question/list", "GET", "/api/question/list", params={"lang": "zh-CN"}) or []
        record("题目列表不泄露答案", all("is_correct" not in o for q in qs for o in (q.get("options") or [])), f"{len(qs)} 题")
        levels = check_json(
            client, "GET /api/question/levels", "GET", "/api/question/levels",
            params={"lang": "zh-CN", "user_id": "guest-smoke"},
        ) or []
        record("闯关关卡非空", len(levels) > 0, f"{len(levels)} 关，首关解锁={levels[0].get('unlocked') if levels else None}")
        if qs:
            sub = check_json(
                client, "POST /api/question/submit", "POST", "/api/question/submit",
                json={"question_id": qs[0]["id"], "user_answer": "A", "user_id": "guest-smoke", "lang": "zh-CN"},
            ) or {}
            record("提交作答返回判分与解析字段", "is_right" in sub and "correct_keys" in sub, str(sub.get("is_right")))
        check_json(
            client, "GET /api/question/wrongbook", "GET", "/api/question/wrongbook",
            params={"lang": "zh-CN", "user_id": "guest-smoke"},
        )
        check_json(
            client, "GET /api/question/stats", "GET", "/api/question/stats",
            params={"lang": "zh-CN", "user_id": "guest-smoke"},
        )
        check_json(
            client, "GET /api/question/certificate/mine", "GET", "/api/question/certificate/mine",
            params={"lang": "zh-CN", "user_id": "guest-smoke"},
        )
        if levels:
            first = levels[0]
            lq = check_json(
                client, "GET /api/question/list?level_key=", "GET", "/api/question/list",
                params={"lang": "zh-CN", "level_key": first["key"]},
            ) or []
            record("关卡题目过滤生效", len(lq) == first.get("question_count"), f"关卡={len(lq)} 声明={first.get('question_count')}")
            answers = [{"question_id": q["id"], "user_answer": "A"} for q in lq]
            res = check_json(
                client, "POST /api/question/level/submit", "POST", "/api/question/level/submit",
                json={"level_key": first["key"], "answers": answers, "user_id": "guest-smoke", "lang": "zh-CN"},
            ) or {}
            record(
                "关卡提交返回判分/通过线/解锁字段",
                all(k in res for k in ("score", "pass_score", "passed", "all_passed")),
                f"score={res.get('score')} pass_score={res.get('pass_score')}",
            )

        # ---------- 知识库 ----------
        if args.with_llm:
            check_json(
                client, "POST /api/knowledge/query", "POST", "/api/knowledge/query",
                json={"question": "四渡赤水的意义是什么？", "lang": "zh-CN"}, expect="raw",
            )
            check_json(client, "POST /api/admin/knowledge/lint", "POST", "/api/admin/knowledge/lint", headers=auth, json={})
        else:
            record("LLM 问答/Lint", True, "已跳过（加 --with-llm 启用）")

        # ---------- TTS（四个 voice_type 对应「系统设置 → 音色」的三个场景） ----------
        for voice_type, sample in (
            ("narrator", "红军不怕远征难"),
            ("narrator_male", "红军不怕远征难"),
            ("poem", "西风烈，长空雁叫霜晨月"),
            ("poem_female", "西风烈，长空雁叫霜晨月"),
        ):
            resp = client.post(
                "/api/tts/speak",
                json={"text": sample, "voice_type": voice_type, "lang": "zh-CN"},
            )
            record(
                f"POST /api/tts/speak (zh-CN/{voice_type})",
                resp.status_code == 200 and len(resp.content) > 1000,
                f"{len(resp.content)} bytes, cache={resp.headers.get('X-Audio-Cache')}",
            )
        resp_en = client.post("/api/tts/speak", json={"text": "The Long March", "voice_type": "narrator", "lang": "en-US"})
        record("POST /api/tts/speak (en-US)", resp_en.status_code == 200 and len(resp_en.content) > 1000, f"{len(resp_en.content)} bytes, cache={resp_en.headers.get('X-Audio-Cache')}")
        resp_en_poem = client.post("/api/tts/speak", json={"text": "The Red Army fears no expedition", "voice_type": "poem_female", "lang": "en-US"})
        record("POST /api/tts/speak (en-US/poem_female)", resp_en_poem.status_code == 200 and len(resp_en_poem.content) > 1000, f"{len(resp_en_poem.content)} bytes")
        check_json(client, "GET /api/tts/cache/stats", "GET", "/api/tts/cache/stats", headers=auth)

        # ---------- 认证：研学学习者测试账号（种子数据，保留不删除） ----------
        learner = check_json(
            client, "POST /api/auth/login (learner)", "POST", "/api/auth/login",
            json={"username": LEARNER_USER, "password": LEARNER_PASS},
        ) or {}
        record(
            "learner 为研学学习者角色",
            (learner.get("user") or {}).get("role") == 3,
            f"role={(learner.get('user') or {}).get('role')} name={(learner.get('user') or {}).get('role_name')}",
        )

        # ---------- 管理后台（只读 + 鉴权校验） ----------
        check_json(client, "GET /api/admin/dashboard", "GET", "/api/admin/dashboard", headers=auth)
        check_json(client, "GET /api/admin/users", "GET", "/api/admin/users", headers=auth)
        check_json(client, "GET /api/admin/config", "GET", "/api/admin/config", headers=auth)
        check_json(client, "GET /api/admin/nodes", "GET", "/api/admin/nodes", headers=auth)
        check_json(client, "GET /api/admin/persons", "GET", "/api/admin/persons", headers=auth)
        check_json(client, "GET /api/admin/questions", "GET", "/api/admin/questions", headers=auth)
        check_json(client, "GET /api/admin/assets", "GET", "/api/admin/assets", headers=auth)
        check_json(client, "GET /api/admin/knowledge/tasks", "GET", "/api/admin/knowledge/tasks", headers=auth)
        check_json(client, "GET /api/admin/knowledge/reviews", "GET", "/api/admin/knowledge/reviews", headers=auth)
        check_json(client, "GET /api/admin/stats/exam", "GET", "/api/admin/stats/exam", headers=auth)
        anon = client.get("/api/admin/dashboard")
        record("后台接口匿名访问被拒", anon.status_code in (401, 403), f"HTTP {anon.status_code}")

    return print_results()


def print_results() -> int:
    width = max(len(name) for name, _, _ in results) + 2
    print("\n" + "=" * (width + 46))
    print("长征数字展 V0.2 接口冒烟测试")
    print("=" * (width + 46))
    failed = 0
    for name, status, detail in results:
        if status == "FAIL":
            failed += 1
        print(f"{name:<{width}} {status:<5} {detail}")
    print("-" * (width + 46))
    print(f"合计 {len(results)} 项，通过 {len(results) - failed} 项，失败 {failed} 项")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
