"""LLM 网关：被测模型与裁判模型分开配置；支持重试/超时；测试环境使用确定性 FakeLLM。"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass

import httpx

from app.core.config import get_settings
from app.core.errors import LLM_ERROR, AppError

settings = get_settings()


@dataclass
class LLMResult:
    content: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0


class LLMGateway:
    """OpenAI 兼容 Chat Completions 网关。"""

    def __init__(self, base_url: str, api_key: str, model: str, temperature: float):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.temperature = temperature
        self.timeout = httpx.Timeout(60.0, connect=10.0)

    def invoke(self, prompt: str, *, max_tokens: int = 1024) -> LLMResult:
        if not self.api_key:
            raise AppError(LLM_ERROR, "LLM_API_KEY 未配置")
        last_exc: Exception | None = None
        for _attempt in range(3):
            try:
                with httpx.Client(timeout=self.timeout) as client:
                    resp = client.post(
                        f"{self.base_url}/chat/completions",
                        headers={
                            "Authorization": f"Bearer {self.api_key}",
                            "Content-Type": "application/json",
                        },
                        json={
                            "model": self.model,
                            "messages": [{"role": "user", "content": prompt}],
                            "temperature": self.temperature,
                            "max_tokens": max_tokens,
                        },
                    )
                if resp.status_code >= 500:
                    raise RuntimeError(f"LLM HTTP {resp.status_code}")
                if resp.status_code >= 400:
                    raise AppError(LLM_ERROR, f"LLM 请求失败: {resp.status_code} {resp.text[:200]}")
                data = resp.json()
                return LLMResult(
                    content=data["choices"][0]["message"]["content"],
                    model=data.get("model", self.model),
                    prompt_tokens=data.get("usage", {}).get("prompt_tokens", 0),
                    completion_tokens=data.get("usage", {}).get("completion_tokens", 0),
                )
            except AppError:
                raise
            except Exception as exc:  # 网络/5xx：重试
                last_exc = exc
        raise AppError(LLM_ERROR, f"LLM 调用失败（重试 3 次）: {last_exc}")

    async def astream(self, prompt: str, *, max_tokens: int = 1024):
        """流式输出。为保持 P0 简单可靠：非流式调用后按句切分逐段 yield，接口层包装为 SSE。"""
        result = self.invoke(prompt, max_tokens=max_tokens)
        for piece in re.split(r"(?<=[。！？.!?\n])", result.content):
            if piece:
                yield piece


class FakeLLM(LLMGateway):
    """测试用确定性 LLM：依据资料中出现的关键词作答并标注引用。"""

    def __init__(self) -> None:
        super().__init__("http://fake", "fake", "fake-model", 0.0)

    def invoke(self, prompt: str, *, max_tokens: int = 1024) -> LLMResult:
        if "只输出 JSON" in prompt:
            # Judge 输出：若答案中明确表示未提及，则判 0；否则若资料与答案有实质重叠则判 1
            answer_match = re.search(r"答案：(.*)", prompt, re.S)
            context_match = re.search(r"资料：(.*?)答案：", prompt, re.S)
            answer = answer_match.group(1).strip() if answer_match else ""
            context = context_match.group(1).strip() if context_match else ""
            score = 0
            if "资料中未提及" not in answer and answer:
                terms = {t for t in re.findall(r"[\u4e00-\u9fff]{2,6}", context)}
                score = 1 if any(t in answer for t in terms) else 0
            reason = "答案由资料支持" if score else "答案缺少资料依据"
            return LLMResult(json.dumps({"score": score, "reason": reason}, ensure_ascii=False), "fake-judge")
        # 生成：从资料中抽取最相关句子，附 [1] 引用
        m = re.search(r"问题：(.*)", prompt, re.S)
        question = m.group(1).strip() if m else ""
        docs = re.findall(r"\[(\d+)\]\s*(.+)", prompt)
        if not docs:
            return LLMResult("资料中未提及。", "fake-model")
        # 以 2 字词组为匹配单元，避免"年"这类单字造成资料外问题误命中
        terms = [
            question[i : i + 2]
            for i in range(len(question) - 1)
            if re.fullmatch(r"[\u4e00-\u9fff]{2}", question[i : i + 2])
        ]
        best_n, best_line, best_hits = "1", "", 0
        for n, line in docs:
            hits = sum(1 for t in terms if t in line)
            if hits > best_hits:
                best_hits, best_n, best_line = hits, n, line.strip()
        if best_hits < 2:
            return LLMResult("资料中未提及。", "fake-model")
        return LLMResult(f"根据资料，{best_line}[{best_n}]。", "fake-model")


def build_llm() -> LLMGateway:
    # APP_ENV=test 恒用 FakeLLM；dev/prod 可通过 LLM_MODE=fake 开启零依赖离线演示
    if settings.is_test or os.getenv("APP_ENV") == "test" or settings.LLM_MODE == "fake":
        return FakeLLM()
    return LLMGateway(
        settings.LLM_BASE_URL, settings.LLM_API_KEY, settings.LLM_MODEL, settings.LLM_TEMPERATURE
    )


def build_judge() -> LLMGateway:
    if settings.is_test or os.getenv("APP_ENV") == "test" or settings.JUDGE_MODE == "fake":
        return FakeLLM()
    return LLMGateway(settings.JUDGE_BASE_URL, settings.JUDGE_API_KEY, settings.JUDGE_MODEL, 0.0)
