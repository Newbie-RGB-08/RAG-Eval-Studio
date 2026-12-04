"""Pydantic 请求/响应模型。"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class LoginIn(BaseModel):
    username: str
    password: str


class LoginOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class KBIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str | None = None
    chunk_size: int = Field(default=500, ge=50, le=4000)
    chunk_overlap: int = Field(default=50, ge=0, le=1000)

    def validated(self) -> "KBIn":
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap 必须小于 chunk_size")
        return self


class KBOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str | None = None
    chunk_size: int
    chunk_overlap: int
    doc_count: int = 0


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kb_id: int
    filename: str
    status: str
    chunk_count: int
    error_msg: str | None = None
    created_at: datetime | None = None


class QueryIn(BaseModel):
    kb_id: int
    question: str = Field(min_length=1, max_length=2000)
    session_id: str | None = None
    top_k: int = Field(default=4, ge=1, le=20)


class DebugIn(BaseModel):
    kb_id: int
    question: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=4, ge=1, le=20)


class HitOut(BaseModel):
    chunk_id: int
    content: str
    source: str | None = None
    page_no: int | None = None
    score: float


class DatasetIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    source: str = Field(default="manual", pattern="^(manual|csv)$")


class DatasetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    source: str
    created_at: datetime | None = None


class CaseIn(BaseModel):
    question: str = Field(min_length=1)
    reference_answer: str | None = None
    reference_doc_ids: str | None = None


class CasesIn(BaseModel):
    cases: list[CaseIn]


class CaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    dataset_id: int
    question: str
    reference_answer: str | None = None
    reference_doc_ids: str | None = None


class RunIn(BaseModel):
    kb_id: int
    dataset_id: int
    config: dict = Field(default_factory=dict)


class RunOut(BaseModel):
    run_id: int
