"""应用配置：所有配置项来自环境变量 / .env，禁止在代码中写死密钥。"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", case_sensitive=False
    )

    APP_ENV: str = "dev"
    SECRET_KEY: str = "change-me-in-prod"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    # 前端直连 API 时的允许来源（逗号分隔）；dev(5173) 与 preview(4173) 均放行
    CORS_ORIGINS: str = (
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173"
    )

    # SQLAlchemy DSN；测试环境通过环境变量切换为 sqlite
    DATABASE_URL: str = "mysql+pymysql://root:root@mysql:3306/aiqa?charset=utf8mb4"

    REDIS_URL: str = "redis://redis:6379/0"

    MINIO_ENDPOINT: str = "http://minio:9000"
    MINIO_ACCESS_KEY: str = "minioadmin"
    MINIO_SECRET_KEY: str = "minioadmin"
    MINIO_BUCKET: str = "rag-docs"
    # 本地对象存储根目录（APP_ENV=test 时使用）
    LOCAL_STORAGE_DIR: str = "/tmp/rag-eval-studio-test"

    PG_HOST: str = "postgres"
    PG_PORT: int = 5432
    PG_USER: str = "postgres"
    PG_PASSWORD: str = "postgres"
    PG_DB: str = "vectordb"

    LLM_BASE_URL: str = "https://api.deepseek.com/v1"
    LLM_API_KEY: str = ""
    LLM_MODEL: str = "deepseek-chat"
    LLM_TEMPERATURE: float = 0.3
    # api（生产，走 OpenAI 兼容网关）| fake（离线演示，无需任何 API key，确定性作答）
    LLM_MODE: str = "api"

    JUDGE_BASE_URL: str = "https://api.deepseek.com/v1"
    JUDGE_API_KEY: str = ""
    JUDGE_MODEL: str = "deepseek-reasoner"
    JUDGE_TEMPERATURE: float = 0.0
    JUDGE_MODE: str = "api"

    EMBEDDING_MODEL: str = "BAAI/bge-m3"
    EMBEDDING_DIM: int = 1024
    EMBEDDING_MODE: str = "api"  # api | local | fake(test)
    EMBEDDING_BASE_URL: str = "http://localhost:11434/v1"
    EMBEDDING_API_KEY: str = ""

    LANGFUSE_PUBLIC_KEY: str = ""
    LANGFUSE_SECRET_KEY: str = ""
    LANGFUSE_HOST: str = "http://langfuse:3000"

    MAX_UPLOAD_BYTES: int = 50 * 1024 * 1024
    TOP_K_DEFAULT: int = 4
    EVAL_CONCURRENCY: int = 2
    PARSE_TIMEOUT_SECONDS: int = 120
    STALE_PARSING_MINUTES: int = 10
    STALE_RUN_MULTIPLIER: int = 3
    MAX_QUESTION_CHARS: int = 2000

    @property
    def is_test(self) -> bool:
        return self.APP_ENV == "test"

    @property
    def pg_dsn(self) -> str:
        return f"postgresql://{self.PG_USER}:{self.PG_PASSWORD}@{self.PG_HOST}:{self.PG_PORT}/{self.PG_DB}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
