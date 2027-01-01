from functools import lru_cache
from typing import Literal

from pydantic import Field, HttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "cloudwise"
    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    buyer_host: str = "127.0.0.1"
    buyer_port: int = Field(default=8001, ge=1, le=65535)

    seller_api_url: HttpUrl = HttpUrl("http://localhost:8000")
    frontend_url: HttpUrl = HttpUrl("http://localhost:5173")
    request_timeout_seconds: float = Field(default=10.0, gt=0, le=60)

    aws_region: str = "us-east-1"
    bedrock_model_id: str = "us.anthropic.claude-haiku-4-5-20251001-v1:0"

    agentcore_runtime_arn: str = ""

    cognito_user_pool_id: str = ""
    cognito_client_id: str = ""
    dynamodb_endpoint_url: str = ""
    ownership_table_name: str = "cloudwise-ownership"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
