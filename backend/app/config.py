from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


from .benchmarking.policy import BenchmarkPolicy


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    database_url: str = "postgresql+psycopg://marginlens:marginlens@127.0.0.1:5432/marginlens"
    cors_origins: list[str] = ["http://localhost:5173"]
    benchmark_policy: BenchmarkPolicy = Field(default_factory=BenchmarkPolicy)

    openai_api_key: SecretStr | None = None
    openai_model: str = Field(default="gpt-6.2-sol", min_length=1, max_length=120, pattern=r"^[a-zA-Z0-9_.:-]+$")
    ai_reviewer_model: str = Field(default="gpt-6.2-sol", min_length=1, max_length=120, pattern=r"^[a-zA-Z0-9_.:-]+$")
    ai_enabled: bool = False
    ai_request_timeout_seconds: float = Field(default=20, gt=0, le=120, allow_inf_nan=False)
    ai_execution_deadline_seconds: float = Field(default=30, gt=0, le=120, allow_inf_nan=False)
    ai_max_tool_rounds: int = Field(default=5, ge=0, le=10)
    ai_max_tool_calls: int = Field(default=10, ge=0, le=30)
    ai_max_input_tokens: int = Field(default=60_000, ge=1024, le=150_000)
    ai_max_output_tokens: int = Field(default=4000, ge=128, le=8000)

    observability_enabled: bool = False
    developer_access_token: SecretStr | None = None
