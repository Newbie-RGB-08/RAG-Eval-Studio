"""可观测层：Langfuse 单例 + 可替换的进程内 tracer。

- 生产：若配置了 LANGFUSE_PUBLIC_KEY/SECRET_KEY，则把 trace/span 同步到 Langfuse；
- 测试 / 未配置：仅写入进程内 tracer，供测试断言 trace 结构。
Langfuse 不可达时降级为本地记录，绝不阻塞主流程。
"""

from __future__ import annotations

import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

from app.core.config import get_settings

settings = get_settings()


@dataclass
class SpanRecord:
    name: str
    trace_id: str
    start_ms: int
    end_ms: int | None = None
    data: dict[str, Any] = field(default_factory=dict)


class InMemoryTracer:
    """进程内 tracer：记录 trace/span 供测试断言；生产也可作为降级通道。"""

    def __init__(self) -> None:
        self.traces: dict[str, list[SpanRecord]] = {}
        self.spans: list[SpanRecord] = []

    def new_trace(self, name: str, **data: Any) -> str:
        trace_id = uuid.uuid4().hex
        self.traces[trace_id] = []
        self.record(trace_id, name, **data)
        return trace_id

    def record(self, trace_id: str, name: str, **data: Any) -> SpanRecord:
        span = SpanRecord(name=name, trace_id=trace_id, start_ms=int(time.time() * 1000), data=data)
        span.end_ms = span.start_ms
        self.spans.append(span)
        self.traces.setdefault(trace_id, []).append(span)
        return span

    @contextmanager
    def span(self, trace_id: str, name: str, **data: Any):
        span = SpanRecord(name=name, trace_id=trace_id, start_ms=int(time.time() * 1000), data=data)
        try:
            yield span
        finally:
            span.end_ms = int(time.time() * 1000)
            self.spans.append(span)
            self.traces.setdefault(trace_id, []).append(span)

    def spans_named(self, name: str) -> list[SpanRecord]:
        return [s for s in self.spans if s.name == name]

    def clear(self) -> None:
        self.traces.clear()
        self.spans.clear()


tracer = InMemoryTracer()


class LangfuseBridge:
    """可选桥接：有 key 时尝试初始化 Langfuse client，失败时静默降级。"""

    def __init__(self) -> None:
        self.client: Any | None = None
        if settings.LANGFUSE_PUBLIC_KEY and settings.LANGFUSE_SECRET_KEY:
            try:
                from langfuse import Langfuse

                self.client = Langfuse(
                    public_key=settings.LANGFUSE_PUBLIC_KEY,
                    secret_key=settings.LANGFUSE_SECRET_KEY,
                    host=settings.LANGFUSE_HOST,
                )
            except Exception:
                self.client = None

    def available(self) -> bool:
        return self.client is not None

    def trace(self, name: str, trace_id: str, **data: Any) -> None:
        if self.client is None:
            return
        try:
            self.client.trace(name=name, id=trace_id, metadata=data)
        except Exception:
            pass

    def span(self, trace_id: str, name: str, **data: Any) -> None:
        if self.client is None:
            return
        try:
            self.client.span(trace_id=trace_id, name=name, metadata=data)
        except Exception:
            pass


langfuse = LangfuseBridge()


def start_trace(name: str, **data: Any) -> str:
    trace_id = tracer.new_trace(name, **data)
    langfuse.trace(name, trace_id, **data)
    return trace_id


def record_span(trace_id: str, name: str, **data: Any) -> None:
    tracer.record(trace_id, name, **data)
    langfuse.span(trace_id, name, **data)
