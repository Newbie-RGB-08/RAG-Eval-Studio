"""跨数据库方言回归：看板详情的排序表达式必须在 MySQL 上也能编译。

背景：原实现用 .nullslast()，SQLite 测试全绿但 MySQL 8.0 报 1064 语法错误，
导致评测看板 GET /api/v1/eval/runs/{id} 在生产容器里 500。
"""

from sqlalchemy import select
from sqlalchemy.dialects import mysql, postgresql, sqlite

from app.api.v1.eval import WORST_CASES_ORDER
from app.models import EvalResult


def test_worst_cases_order_compiles_on_mysql_pg_sqlite():
    stmt = select(EvalResult).order_by(*WORST_CASES_ORDER).limit(10)
    for dialect in (mysql.dialect(), postgresql.dialect(), sqlite.dialect()):
        sql = str(stmt.compile(dialect=dialect))
        assert "ORDER BY" in sql.upper()
        assert "NULLS LAST" not in sql.upper(), f"{dialect.name} 生成了不兼容语法: {sql}"
        assert "CASE" in sql.upper(), "NULL 分数应通过 CASE 排到最后"
