"""FastAPI 入口：lifespan、路由注册、统一异常、CORS。"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.errors import INTERNAL, AppError
from app.core.observability import langfuse, start_trace
from app.services.container import build_services
from app.tasks.recovery import recover_interrupted_work

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 测试与本地无 Docker 环境：自动建表（生产必须走 alembic）
    if settings.is_test or settings.DATABASE_URL.startswith("sqlite"):
        Base.metadata.create_all(bind=engine)
    app.state.services = build_services()
    with SessionLocal() as db:
        recover_interrupted_work(db)
    app.state.trace_id = start_trace("app_startup", env=settings.APP_ENV)
    yield


app = FastAPI(
    title="RAG-Eval Studio API",
    version="1.0.0",
    docs_url="/docs",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AppError)
async def app_error_handler(_: Request, exc: AppError):
    # 业务错误码（4001/4004 等）不能直接作为 HTTP 状态码，映射到合法 HTTP 状态
    http_status = exc.code if 100 <= exc.code < 600 else (400 if exc.code < 5000 else 500)
    return JSONResponse(status_code=http_status, content={"code": exc.code, "msg": exc.msg})


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=400,
        content={"code": 400, "msg": "请求参数错误", "detail": str(exc.errors())[:500]},
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(_: Request, exc: Exception):
    return JSONResponse(status_code=500, content={"code": INTERNAL.code, "msg": INTERNAL.msg})


@app.get("/health")
def health():
    return {"status": "ok", "langfuse": langfuse.available()}


# 路由注册（W1–W5 逐步接入）
from app.api.v1 import auth, debug, documents, kb, query  # noqa: E402
from app.api.v1 import eval as eval_api  # noqa: E402

for router in (auth.router, kb.router, documents.router, query.router, debug.router, eval_api.router):
    app.include_router(router, prefix="/api/v1")
