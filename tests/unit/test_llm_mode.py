"""演示模式开关单测：默认 api 不改生产行为，fake 时走确定性 FakeLLM。"""

from app.core.config import get_settings
from app.core.llm import FakeLLM, LLMGateway, build_judge, build_llm


def test_model_mode_switch(monkeypatch):
    settings = get_settings()
    # 脱离 pytest 的 APP_ENV=test 环境，模拟 dev/prod
    monkeypatch.setattr(settings, "APP_ENV", "dev")
    monkeypatch.delenv("APP_ENV", raising=False)

    monkeypatch.setattr(settings, "LLM_MODE", "api")
    monkeypatch.setattr(settings, "JUDGE_MODE", "api")
    assert isinstance(build_llm(), LLMGateway)
    assert isinstance(build_judge(), LLMGateway)

    monkeypatch.setattr(settings, "LLM_MODE", "fake")
    monkeypatch.setattr(settings, "JUDGE_MODE", "fake")
    assert isinstance(build_llm(), FakeLLM)
    assert isinstance(build_judge(), FakeLLM)
