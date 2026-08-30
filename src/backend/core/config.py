from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"

    # Database connection, supplied as discrete parts. The SQLAlchemy URLs are
    # assembled from these so the same values feed the app, Alembic, and the
    # docker Postgres service.
    db_user: str = "dihadi_username"
    db_password: str = "dihadi_password"
    db_host: str = "127.0.0.1"
    db_port: int = 5432
    db_name: str = "dihadi_dev"
    test_db_name: str = "dihadi_test"

    def _database_url(self, name: str) -> str:
        return (
            f"postgresql+psycopg://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{name}"
        )

    @property
    def database_url(self) -> str:
        return self._database_url(self.db_name)

    @property
    def test_database_url(self) -> str:
        return self._database_url(self.test_db_name)


@lru_cache
def get_settings() -> Settings:
    return Settings()
