import pytest

from app.config import ConfigError, Settings, require_database_url


def valid_env() -> dict[str, str]:
    return {
        "PDL_SERVICE_TOKEN": "test-service-token-0123456789abcdef",
        "PDL_PG_DSN": "postgresql+psycopg://pdl:pg-test-password@localhost:15432/pdl_knowledge",
        "PDL_MINIO_ENDPOINT": "http://127.0.0.1:19000",
        "PDL_MINIO_ACCESS_KEY": "pdl_app",
        "PDL_MINIO_SECRET_KEY": "minio-test-secret",
        "PDL_MINIO_BUCKET": "pdl-knowledge",
        "PDL_CHAT_API_KEY": "chat-test-secret",
        "PDL_EMBEDDING_API_KEY": "embedding-test-secret",
    }


def test_settings_load_required_and_optional_values() -> None:
    settings = Settings.from_env(valid_env())
    assert settings.minio_endpoint == "http://127.0.0.1:19000"
    assert settings.embedding_dimensions == 1024
    assert settings.chat_api_key == "chat-test-secret"
    assert settings.chat_vendor == "aliyun"
    assert settings.chat_thinking_mode == "disabled"
    assert settings.chat_temperature is None


@pytest.mark.parametrize(
    "name",
    [
        "PDL_SERVICE_TOKEN",
        "PDL_PG_DSN",
        "PDL_MINIO_ENDPOINT",
        "PDL_MINIO_ACCESS_KEY",
        "PDL_MINIO_SECRET_KEY",
        "PDL_MINIO_BUCKET",
    ],
)
def test_settings_require_each_variable(name: str) -> None:
    env = valid_env()
    env[name] = ""
    with pytest.raises(ConfigError, match=name):
        Settings.from_env(env)


def test_settings_repr_hides_credentials() -> None:
    env = valid_env()
    rendered = repr(Settings.from_env(env))
    for name in (
        "PDL_SERVICE_TOKEN",
        "PDL_PG_DSN",
        "PDL_MINIO_ACCESS_KEY",
        "PDL_MINIO_SECRET_KEY",
        "PDL_CHAT_API_KEY",
        "PDL_EMBEDDING_API_KEY",
    ):
        assert env[name] not in rendered


def test_config_errors_do_not_expose_values() -> None:
    env = valid_env()
    env["PDL_SERVICE_TOKEN"] = ""
    with pytest.raises(ConfigError) as error:
        Settings.from_env(env)
    assert "pg-test-password" not in str(error.value)
    assert "minio-test-secret" not in str(error.value)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("PDL_CHAT_VENDOR", "infer-from-url"),
        ("PDL_CHAT_THINKING_MODE", "auto"),
        ("PDL_CHAT_TEMPERATURE", "not-a-number"),
        ("PDL_CHAT_TEMPERATURE", "2.1"),
    ],
)
def test_chat_profile_rejects_invalid_values(name: str, value: str) -> None:
    env = valid_env()
    env[name] = value
    with pytest.raises(ConfigError, match=name):
        Settings.from_env(env)


def test_embedding_dimensions_are_fixed() -> None:
    env = valid_env()
    env["PDL_EMBEDDING_DIMENSIONS"] = "768"
    with pytest.raises(ConfigError, match="1024"):
        Settings.from_env(env)


def test_migration_requires_database_url_without_leaking_other_values() -> None:
    with pytest.raises(ConfigError, match="PDL_PG_DSN"):
        require_database_url({"PDL_MINIO_SECRET_KEY": "do-not-expose"})
