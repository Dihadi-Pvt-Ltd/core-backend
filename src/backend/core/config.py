from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    # TODO: implement dynamic db url to fetch different urls for dev, staging and deployment
    database_url: str = Field(
        default="postgresql+psycopg://dihadi_username:dihadi_password@127.0.0.1:5432/dihadi_dev"
    )
    test_database_url: str = Field(
        default="postgresql+psycopg://dihadi_username:dihadi_password@127.0.0.1:5432/dihadi_test"
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
