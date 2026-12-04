"""首版迁移：基于 ORM 元数据创建/回滚全部业务表。

P0 采用元数据驱动的基线迁移；后续结构变更继续用 alembic revision --autogenerate 生成差异脚本。
"""

from app.core.database import Base
from app.models import entities  # noqa: F401
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    Base.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
