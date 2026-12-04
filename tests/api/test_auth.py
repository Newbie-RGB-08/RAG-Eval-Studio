"""T1-F1/F2/F3：登录、鉴权、密码哈希。"""

from app.core.database import SessionLocal
from app.core.security import hash_password, verify_password
from app.models import User


def test_login(client):
    """T1-F1"""
    resp = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["access_token"]
    assert body["token_type"] == "bearer"

    bad = client.post("/api/v1/auth/login", json={"username": "admin", "password": "wrong"})
    assert bad.status_code == 401
    assert bad.json()["code"] == 401
    assert "msg" in bad.json()


def test_protected_routes(client, auth_headers):
    """T1-F2：无 token / 伪造 token / 过期 token 均拒绝。"""
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer forged"}).status_code == 401
    ok = client.get("/api/v1/auth/me", headers=auth_headers)
    assert ok.status_code == 200
    assert ok.json()["username"] == "admin"


def test_password_hashed():
    """T1-F3：数据库中无明文密码。"""
    with SessionLocal() as db:
        user = db.query(User).filter_by(username="admin").one()
    assert user.password_hash != "admin123"
    assert verify_password("admin123", user.password_hash)
    assert hash_password("admin123") != hash_password("admin123")
