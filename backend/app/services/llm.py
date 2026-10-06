"""LLM 调用统一封装。

知识库采用 llm-wiki 模式，所有 LLM 能力（摄取/问答/出题/翻译/Lint）
通过本模块调用，便于替换模型供应商（OpenAI / DeepSeek / 自建等）。
"""

from dataclasses import dataclass

import httpx

from app.config import settings


@dataclass
class LLMResult:
    content: str
    raw: dict | None = None


class LLMClient:
    """极简 LLM 客户端封装（OpenAI 兼容 chat/completions）。"""

    def __init__(self) -> None:
        self.api_base = settings.llm_api_base
        self.api_key = settings.llm_api_key
        self.model = settings.llm_model

    def chat(self, system: str, user: str, max_tokens: int = 2000) -> LLMResult:
        """单轮对话调用。"""
        if not self.api_base:
            raise RuntimeError("LLM 未配置：请设置 LLM_API_BASE / LLM_API_KEY / LLM_MODEL")
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "max_tokens": max_tokens,
        }
        headers = {"Authorization": f"Bearer {self.api_key}"}
        resp = httpx.post(
            f"{self.api_base.rstrip('/')}/chat/completions",
            json=payload,
            headers=headers,
            timeout=60.0,
        )
        resp.raise_for_status()
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
        return LLMResult(content=content, raw=data)


# 模块级单例
llm_client = LLMClient()
