from pathlib import Path

from pydantic_settings import BaseSettings

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    KEITARO_API_KEY: str
    KEITARO_API_URL: str
    
    # DB
    DB_HOST: str
    DB_PORT: int
    DB_USER: str
    DB_PASS: str
    DB_NAME: str


    @property
    def DATABASE_URL(self) -> str:
        """Builds the async database URL for asyncpg.

        Returns:
          A `postgresql+asyncpg://` connection string assembled from the
          `DB_*` settings.
        """
        return (
            f"postgresql+asyncpg://{self.DB_USER}:{self.DB_PASS}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
        )

    model_config = {"env_file": BASE_DIR / ".env"}


settings = Settings() #type: ignore
