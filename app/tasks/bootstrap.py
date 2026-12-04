"""启动前初始化：幂等创建默认管理员账号（一键拉起 DoD 第 1 条）。

仅当 user 表为空时创建；已存在任何用户则跳过，不会覆盖或重置密码。
生产环境务必通过 DEFAULT_ADMIN_PASSWORD 覆盖默认密码。
"""

from __future__ import annotations

import os

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import User


def bootstrap_admin() -> None:
    with SessionLocal() as db:
        if db.query(User).count() > 0:
            return
        password = os.getenv("DEFAULT_ADMIN_PASSWORD", "admin123")
        db.add(User(username="admin", password_hash=hash_password(password)))
        db.commit()


if __name__ == "__main__":
    bootstrap_admin()
