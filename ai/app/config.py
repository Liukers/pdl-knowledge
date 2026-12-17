import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import lru_cache


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Settings:
    service_token: str = field(repr=False)
    pg_dsn: str = field(repr=False)
    minio_endpoint: str
    minio_access_key: str = field(repr=False)
    minio_secret_key: str = field(repr=False)
    minio_bucket: str
    chat_base_url: str = ""
    chat_api_key: str = field(default="", repr=False)
    chat_model: str = ""
    chat_vendor: str = "aliyun"
    chat_thinking_mode: str = "disabled"
    chat_temperature: float | None = None
    embedding_base_url: str = ""
    embedding_api_key: str = field(default="", repr=False)
    embedding_model: str = ""
    embedding_dimensions: int = 1024
    similarity_threshold: float = 0.6266976640975941
    worker_heartbeat_timeout_seconds: int = 15
    health_disk_min_free_mb: int = 256
    health_disk_path: str = "/"
    ingestion_max_text_chars: int = 2_000_000
    ingestion_max_chunks: int = 4000
    embedding_batch_max_chars: int = 8000
    embedding_batch_pace_seconds: float = 0.25

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "Settings":
        env = os.environ if environ is None else environ
        required = (
            "PDL_SERVICE_TOKEN",
            "PDL_PG_DSN",
            "PDL_MINIO_ENDPOINT",
            "PDL_MINIO_ACCESS_KEY",
            "PDL_MINIO_SECRET_KEY",
            "PDL_MINIO_BUCKET",
        )
        missing = [name for name in required if not env.get(name, "").strip()]
        if missing:
            raise ConfigError(f"缺少必需环境变量: {', '.join(missing)}")
        if len(env["PDL_SERVICE_TOKEN"].strip()) < 32:
            raise ConfigError("PDL_SERVICE_TOKEN 至少需要 32 个字符")
        dimensions = int(env.get("PDL_EMBEDDING_DIMENSIONS", "1024"))
        if dimensions != 1024:
            raise ConfigError("PDL_EMBEDDING_DIMENSIONS 首版必须为 1024")
        vendor = env.get("PDL_CHAT_VENDOR", "aliyun").strip()
        if vendor not in ("aliyun", "deepseek", "openai_compatible"):
            raise ConfigError("PDL_CHAT_VENDOR 仅支持 aliyun、deepseek、openai_compatible")
        thinking_mode = env.get("PDL_CHAT_THINKING_MODE", "disabled").strip()
        if thinking_mode not in ("enabled", "disabled"):
            raise ConfigError("PDL_CHAT_THINKING_MODE 仅支持 enabled、disabled")
        temperature_value = env.get("PDL_CHAT_TEMPERATURE", "").strip()
        try:
            temperature = float(temperature_value) if temperature_value else None
        except ValueError as error:
            raise ConfigError("PDL_CHAT_TEMPERATURE 必须是 0 到 2 的数字") from error
        if temperature is not None and not 0 <= temperature <= 2:
            raise ConfigError("PDL_CHAT_TEMPERATURE 必须在 0 到 2 之间")
        return cls(
            service_token=env["PDL_SERVICE_TOKEN"].strip(),
            pg_dsn=env["PDL_PG_DSN"].strip(),
            minio_endpoint=env["PDL_MINIO_ENDPOINT"].strip(),
            minio_access_key=env["PDL_MINIO_ACCESS_KEY"].strip(),
            minio_secret_key=env["PDL_MINIO_SECRET_KEY"].strip(),
            minio_bucket=env["PDL_MINIO_BUCKET"].strip(),
            chat_base_url=env.get("PDL_CHAT_BASE_URL", ""),
            chat_api_key=env.get("PDL_CHAT_API_KEY", ""),
            chat_model=env.get("PDL_CHAT_MODEL", ""),
            chat_vendor=vendor,
            chat_thinking_mode=thinking_mode,
            chat_temperature=temperature,
            embedding_base_url=env.get("PDL_EMBEDDING_BASE_URL", ""),
            embedding_api_key=env.get("PDL_EMBEDDING_API_KEY", ""),
            embedding_model=env.get("PDL_EMBEDDING_MODEL", ""),
            embedding_dimensions=dimensions,
            similarity_threshold=float(env.get("PDL_SIMILARITY_THRESHOLD", "0.6266976640975941")),
            worker_heartbeat_timeout_seconds=int(
                env.get("PDL_WORKER_HEARTBEAT_TIMEOUT_SECONDS", "15")
            ),
            health_disk_min_free_mb=int(env.get("PDL_HEALTH_DISK_MIN_FREE_MB", "256")),
            health_disk_path=env.get("PDL_HEALTH_DISK_PATH", "/"),
            ingestion_max_text_chars=int(env.get("PDL_INGESTION_MAX_TEXT_CHARS", "2000000")),
            ingestion_max_chunks=int(env.get("PDL_INGESTION_MAX_CHUNKS", "4000")),
            embedding_batch_max_chars=int(env.get("PDL_EMBEDDING_BATCH_MAX_CHARS", "8000")),
            embedding_batch_pace_seconds=float(env.get("PDL_EMBEDDING_BATCH_PACE_SECONDS", "0.25")),
        )


def require_database_url(environ: Mapping[str, str] | None = None) -> str:
    env = os.environ if environ is None else environ
    dsn = env.get("PDL_PG_DSN", "").strip()
    if not dsn:
        raise ConfigError("缺少必需环境变量: PDL_PG_DSN")
    return dsn


@lru_cache
def get_settings() -> Settings:
    return Settings.from_env()


if __name__ == "__main__":
    get_settings()
    print("配置加载成功")
