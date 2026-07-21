"""Core configuration via environment variables."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Global Phoenix settings.

    All fields auto-loaded from environment variables or .env file.
    Nested env vars use __ as separator, e.g. OPENAI__API_KEY.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",
    )

    # -- OpenAI --
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_default_model: str = "gpt-4o"

    # -- Anthropic --
    anthropic_api_key: str = ""
    anthropic_base_url: str = "https://api.anthropic.com"
    anthropic_default_model: str = "claude-sonnet-4-6"

    # -- General --
    log_level: str = "INFO"
    default_provider: str = "deepseek"
    llm_max_retries: int = 3

    # -- deepseek --
    deepseek_api_key: str = "sk-684c39ce58424d9c8a3393b69efa5aba"
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_default_model: str = "deepseek-v4-pro"

settings = Settings()
