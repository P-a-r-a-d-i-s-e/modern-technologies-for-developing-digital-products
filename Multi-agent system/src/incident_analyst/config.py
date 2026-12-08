from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ollama_base_url: str = Field(default="http://127.0.0.1:11434")
    model_investigation: str = Field(default="qwen3:0.6b")
    model_verification: str = Field(default="granite3.3:2b")
    model_postmortem: str = Field(default="qwen3:0.6b")
    model_context_size: int = Field(default=2048, ge=512, le=32768)
    model_keep_alive: int = Field(default=0, ge=0)
    model_timeout_seconds: int = Field(default=300, ge=5, le=1800)
    model_max_retries: int = Field(default=1, ge=0, le=3)
    model_temperature: float = Field(default=0.1, ge=0.0, le=1.0)
    model_max_output_tokens: int = Field(default=1024, ge=128, le=4096)
    token_budget_per_run: int = Field(default=12000, ge=500)

    max_input_files: int = Field(default=50, ge=1, le=500)
    max_file_size_bytes: int = Field(default=1_048_576, ge=1024)
    max_events_per_run: int = Field(default=500, ge=10)

    project_root: Path = Field(default_factory=lambda: Path.cwd())
    data_dir: Path = Field(default=Path("data"))
    reports_dir: Path = Field(default=Path("reports"))
    memory_db_path: Path = Field(default=Path("var/memory.db"))
    checkpoint_db_path: Path = Field(default=Path("var/checkpoints.db"))
    observability_dir: Path = Field(default=Path("var/observability"))

    def resolve_path(self, path: Path) -> Path:
        if path.is_absolute():
            return path
        return (self.project_root / path).resolve()


def get_settings(project_root: Path | None = None) -> Settings:
    if project_root is not None:
        return Settings(project_root=project_root.resolve())
    return Settings()
