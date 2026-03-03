import json
import os
from functools import lru_cache
from pydantic import BaseModel
from pydantic_settings import BaseSettings


class TelegramConfig(BaseModel):
    token: str = ""


class DatabaseConfig(BaseModel):
    host: str = "localhost"
    port: int = 5432
    user: str = "postgres"
    password: str = ""
    db_name: str = "postgres"

    @property
    def url(self) -> str:
        return f"postgresql+psycopg2://{self.user}:{self.password}@{self.host}:{self.port}/{self.db_name}"

    @property
    def async_url(self) -> str:
        return f"postgresql+asyncpg://{self.user}:{self.password}@{self.host}:{self.port}/{self.db_name}"


class Settings(BaseSettings):
    telegram: TelegramConfig = TelegramConfig()
    database: DatabaseConfig = DatabaseConfig()

    template: str = "template.md.j2"
    output: str = "out"


@lru_cache
def get_settings() -> Settings:
    with open(os.getenv("APP_SETTINGS_FILE", "settings.json"), "r", encoding="utf-8") as f:
        data = json.load(f)
    settings = Settings().model_validate(data)
    return settings
