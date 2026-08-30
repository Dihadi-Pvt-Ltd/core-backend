from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

AppEnv = Literal["development", "staging", "production", "test"]
LogFormat = Literal["auto", "json", "console"]

# Default level per environment when LOG_LEVEL is not set explicitly.
_ENV_LOG_LEVEL: dict[AppEnv, str] = {
    "development": "DEBUG",
    "test": "WARNING",
    "staging": "INFO",
    "production": "INFO",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: AppEnv = "development"
    log_level: str = "INFO"
    log_format: LogFormat = "auto"
    log_request_body: bool = False
    service_name: str = "dihadi-backend"

    @model_validator(mode="after")
    def _default_log_level_by_env(self) -> Settings:
        if "log_level" not in self.model_fields_set:
            self.log_level = _ENV_LOG_LEVEL[self.app_env]
        return self

    # Base database connection, supplied as discrete parts. Used to assemble the
    # SQLAlchemy URL whenever no per-environment override is set.
    db_user: str = "dihadi_username"
    db_password: str = "dihadi_password"
    db_host: str = "127.0.0.1"
    db_port: int = 5432
    db_name: str = "dihadi_dev"
    test_db_name: str = "dihadi_test"

    # Optional full-URL overrides. `database_url_override` wins outright; failing
    # that, the entry matching `app_env` is used; failing that, the URL is built
    # from the DB_* parts above.
    database_url_override: str | None = None
    development_database_url: str | None = None
    staging_database_url: str | None = None
    production_database_url: str | None = None

    def _assembled_url(self, name: str) -> str:
        return (
            f"postgresql+psycopg://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{name}"
        )

    @property
    def database_url(self) -> str:
        """Resolve the active database URL for the current `app_env`.

        Precedence: `database_url_override` -> `<app_env>_database_url` ->
        assembled from `db_*` parts (`test_db_name` when `app_env == "test"`).
        """
        if self.database_url_override:
            return self.database_url_override

        per_env: str | None = getattr(self, f"{self.app_env}_database_url", None)
        if per_env:
            return per_env

        name = self.test_db_name if self.app_env == "test" else self.db_name
        return self._assembled_url(name)

    @property
    def test_database_url(self) -> str:
        return self._assembled_url(self.test_db_name)


@lru_cache
def get_settings() -> Settings:
    return Settings()
