"""生成与 SSE 事件封装（PRD 模块 4/5）。"""

from __future__ import annotations

import json

from app.core.errors import AppError
from app.core.observability import record_span, start_trace
from app.services.container import Services
from app.services.retriever import Hit

PROMPT_TEMPLATE = """仅根据以下资料回答问题。若资料中没有依据，回答"资料中未提及"。
在引用到的句子末尾用 [编号] 标注来源。

资料：
{context}

问题：{question}
"""


def build_prompt(question: str, hits: list[Hit]) -> str:
    context = "\n\n".join(f"[{i + 1}] {h.content}" for i, h in enumerate(hits))
    return PROMPT_TEMPLATE.format(context=context, question=question)


def build_citations(hits: list[Hit]) -> list[dict]:
    return [
        {
            "n": i + 1,
            "chunk_id": h.chunk_id,
            "source": h.source or "",
            "content": h.content,
            "score": round(h.score, 4),
        }
        for i, h in enumerate(hits)
    ]


def generate_nonstream(
    question: str, hits: list[Hit], services: Services, trace_id: str | None = None
) -> str:
    prompt = build_prompt(question, hits)
    trace_id = trace_id or start_trace("generate", question=question[:200])
    result = services.llm.invoke(prompt)
    record_span(
        trace_id,
        "generation",
        model=result.model,
        prompt_tokens=result.prompt_tokens,
        completion_tokens=result.completion_tokens,
        prompt=prompt[:2000],
        completion=result.content[:2000],
    )
    return result.content


async def sse_events(question: str, hits: list[Hit], services: Services):
    """产出 SSE 帧。异常以 error 事件返回并正常关闭（不中断 HTTP 连接）。"""
    trace_id = start_trace("query", question=question[:200], hit_count=len(hits))
    try:
        prompt = build_prompt(question, hits)
        async for piece in services.llm.astream(prompt):
            yield f"data: {json.dumps({'delta': piece}, ensure_ascii=False)}\n\n"
        citations = build_citations(hits)
        yield f"data: {json.dumps({'citations': citations}, ensure_ascii=False)}\n\n"
        record_span(
            trace_id,
            "generation",
            model=getattr(services.llm, "model", "unknown"),
            prompt=prompt[:2000],
            completion="".join([]) or "streamed",
        )
    except AppError as exc:
        yield f"data: {json.dumps({'error': exc.msg}, ensure_ascii=False)}\n\n"
    except Exception as exc:
        yield f"data: {json.dumps({'error': str(exc)[:300]}, ensure_ascii=False)}\n\n"
    finally:
        yield "data: [DONE]\n\n"
