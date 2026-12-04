"""T4-D1：Judge 输出解析容错。"""

import pytest

from app.core.errors import AppError
from app.services.evaluator import parse_judge_output


@pytest.mark.parametrize(
    "raw,score",
    [
        ('{"score": 1, "reason": "由资料支持"}', 1),
        ('```json\n{"score": 0, "reason": "无依据"}\n```', 0),
        ('裁判结果：{"score": 1, "reason": "支持"} 结束', 1),
    ],
)
def test_parse_valid(raw, score):
    assert parse_judge_output(raw)["score"] == score


def test_parse_invalid():
    with pytest.raises(AppError):
        parse_judge_output("不是 JSON")
    with pytest.raises(AppError):
        parse_judge_output('{"score": 2, "reason": "x"}')
