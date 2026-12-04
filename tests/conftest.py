"""全局测试 fixture：强制 test 环境、隔离数据库与存储。"""

import os
import uuid
from pathlib import Path

os.environ["APP_ENV"] = "test"
os.environ.setdefault("DATABASE_URL", f"sqlite:///{Path(__file__).resolve().parents[1]}/.pytest-tmp/test.db")
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-pytest")

Path(os.environ["DATABASE_URL"].replace("sqlite:///", "")).parent.mkdir(parents=True, exist_ok=True)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.observability import tracer  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from app.services.container import build_services  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _schema():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    app.state.services = build_services()
    with SessionLocal() as db:
        db.add(User(username="admin", password_hash=hash_password("admin123")))
        db.commit()
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def token(client):
    resp = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


@pytest.fixture
def auth_headers(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def services():
    return app.state.services


@pytest.fixture(autouse=True)
def _isolate():
    tracer.clear()
    s = app.state.services
    if hasattr(s.vectors, "clear"):
        s.vectors.clear()
    if hasattr(s.objects, "clear"):
        s.objects.clear()
    yield


@pytest.fixture
def unique_name():
    return f"t{uuid.uuid4().hex[:8]}"
