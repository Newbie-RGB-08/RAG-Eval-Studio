"""服务容器：依赖注入点。测试可替换其中的组件而不改业务代码。"""

from __future__ import annotations

from dataclasses import dataclass

from app.core.llm import LLMGateway, build_judge, build_llm
from app.services.embedding import build_embedding
from app.services.object_store import build_object_store
from app.services.vector_store import build_vector_store


@dataclass
class Services:
    llm: LLMGateway
    judge: LLMGateway
    embedding: object
    vectors: object
    objects: object


def build_services() -> Services:
    return Services(
        llm=build_llm(),
        judge=build_judge(),
        embedding=build_embedding(),
        vectors=build_vector_store(),
        objects=build_object_store(),
    )
