from pathlib import Path

from pydantic_settings import BaseSettings

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    KEITARO_API_KEY: str
    KEITARO_API_URL: str

    model_config = {"env_file": BASE_DIR / ".env"}


settings = Settings()
