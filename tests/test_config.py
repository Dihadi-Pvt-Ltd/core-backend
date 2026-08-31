
# TODO: add test for validating jwt_secret and auth_pepper defaults to be not allowed 
#       in staging / production environment.

import pytest
from pydantic import ValidationError, SecretStr
from backend.core.config import Settings

BASE = {
    "db_user": "u",
    "db_password": "p",
    "db_host": "h",
    "db_port": 5432,
    "db_name": "dev",
    "test_db_name": "test",
}


def test_url_assembled_from_parts_by_default() -> None:
    settings = Settings(**BASE)

    assert settings.database_url == "postgresql+psycopg://u:p@h:5432/dev"


def test_test_env_uses_test_db_name() -> None:
    settings = Settings(app_env="test", **BASE)

    assert settings.database_url == "postgresql+psycopg://u:p@h:5432/test"


def test_per_environment_override_selected_by_app_env() -> None:
    settings = Settings(
        app_env="staging",
        staging_database_url="postgresql+psycopg://s:s@staging/db",
        production_database_url="postgresql+psycopg://x:x@prod/db",
        **BASE,
    )

    assert settings.database_url == "postgresql+psycopg://s:s@staging/db"


def test_explicit_override_beats_per_environment_url() -> None:
    settings = Settings(
        app_env="production",
        production_database_url="postgresql+psycopg://x:x@prod/db",
        database_url_override="postgresql+psycopg://o:o@override/db",
        **BASE,
    )

    assert settings.database_url == "postgresql+psycopg://o:o@override/db"


def test_unset_override_falls_back_to_assembled_url() -> None:
    settings = Settings(app_env="production", **BASE)

    assert settings.database_url == "postgresql+psycopg://u:p@h:5432/dev"


def test_logging_field_defaults() -> None:
    settings = Settings(_env_file=None)

    assert settings.log_format == "auto"
    assert settings.log_request_body is False
    assert settings.service_name == "dihadi-backend"


@pytest.mark.parametrize(
    ("app_env", "expected"),
    [
        ("development", "DEBUG"),
        ("test", "WARNING"),
        ("staging", "INFO"),
        ("production", "INFO"),
    ],
)
def test_log_level_defaults_per_environment(app_env: str, expected: str) -> None:
    assert Settings(_env_file=None, app_env=app_env).log_level == expected


def test_explicit_log_level_overrides_per_environment_default() -> None:
    assert Settings(_env_file=None, app_env="development", log_level="ERROR").log_level == "ERROR"
