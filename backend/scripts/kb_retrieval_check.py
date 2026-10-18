"""知识库检索离线自检（不调用 LLM，秒级返回）。

回归目标：修复「仅靠 index.md 摘要定位 → 细节类问题直接判定为无相关页面」的缺陷。
历史现象：提问"长征起点是哪里"返回 ``史料中未查询到与问题相关的页面。``，
而知识库里 ``raw/battles/ruijin.md``（瑞金·长征出发地）、
``wiki/events/ruijin-departure.zh.md``、``wiki/sources/party-history.zh.md`` 都写了
"中央红军从瑞金出发"。

用法（在 backend/ 目录下执行）：
    .\\.venv\\Scripts\\python.exe scripts\\kb_retrieval_check.py
退出码 0 = 全部通过，1 = 存在失败项。
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.knowledge_wiki import (  # noqa: E402
    MAX_SEARCH_HITS,
    _load_corpus,
    _parse_paths,
    search_corpus,
)

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))


def main() -> int:
    corpus = _load_corpus()
    paths = {d["path"] for d in corpus}
    check("语料扫描包含 wiki/", any(p.startswith("wiki/") for p in paths), f"{len(paths)} 个页面")
    check("语料扫描包含 raw/", any(p.startswith("raw/") for p in paths), f"{len(paths)} 个页面")

    # (问题, 期望命中的页面（可多个，任一命中即可）, 允许的排名)
    # 说明：补录 `wiki/events/ruijin-departure.zh.md` 后，权威层（wiki）页面在词法检索中
    # 排到 `raw/battles/ruijin.md` 之前——属**期望中的改善**，故两个页面都算合格命中。
    RUJIN = ("wiki/events/ruijin-departure.zh.md", "raw/battles/ruijin.md")
    cases = [
        ("长征起点是哪里", RUJIN, 3),
        ("红军长征从哪里出发", RUJIN, 3),
        ("长征的出发地是哪里", RUJIN, 5),
        ("四渡赤水的意义是什么", "wiki/battles/chishui-crossing.zh.md", 5),
        ("长征精神是什么", "wiki/concepts/long-march-spirit.zh.md", 5),
    ]
    for question, expected, top_n in cases:
        hits = [h["path"] for h in search_corpus(question, corpus, limit=MAX_SEARCH_HITS)]
        wanted = expected if isinstance(expected, tuple) else (expected,)
        rank = min((hits.index(p) + 1 for p in wanted if p in hits), default=0)
        label = wanted[0] if len(wanted) == 1 else " 或 ".join(wanted)
        check(
            f"检索「{question}」命中 {label}",
            0 < rank <= top_n,
            f"排名={rank or '未命中'}，返回={hits}",
        )

    # LLM 定位结果过滤：越界/编造路径一律丢弃
    check(
        "丢弃编造路径",
        _parse_paths('["wiki/battles/not-exist.zh.md"]', paths) == [],
        "不存在的页面不应进入钻取阶段",
    )
    check(
        "接受 raw/ 路径",
        _parse_paths('["raw/battles/ruijin.md"]', paths) == ["raw/battles/ruijin.md"],
    )
    # 注意：期望路径必须是**语料中真实存在**的页面，否则 _parse_paths 会（正确地）丢弃它，
    # 使本项变成"假失败"——此前用的 wiki/events/long_march.md 已改名为 long-march-route.zh.md。
    FENCED = "wiki/events/ruijin-departure.zh.md"
    check(
        "容忍代码块包裹",
        _parse_paths(f'```json\n["{FENCED}"]\n```', paths) == [FENCED],
    )
    check(
        "容忍越界路径",
        _parse_paths('["../../etc/passwd.md"]', paths) == [],
    )

    # 无语料清单时的防御性兜底（保持历史行为）
    check(
        "无语料时补 wiki/ 前缀",
        _parse_paths('["battles/xiangjiang-battle.zh.md"]') == ["wiki/battles/xiangjiang-battle.zh.md"],
    )

    width = max(len(name) for name, _, _ in results) + 2
    failed = 0
    print("长征数字展 · 知识库检索离线自检")
    print("-" * (width + 40))
    for name, ok, detail in results:
        if not ok:
            failed += 1
        print(f"{name:<{width}} {'PASS' if ok else 'FAIL'}  {detail}")
    print("-" * (width + 40))
    print(f"合计 {len(results)} 项，通过 {len(results) - failed} 项，失败 {failed} 项")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
