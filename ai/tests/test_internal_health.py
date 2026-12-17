from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.provider_state import reset_provider_results

REQUEST_ID = "11111111-1111-1111-1111-111111111111"


def configure(monkeypatch) -> None:
    monkeypatch.setenv("PDL_SERVICE_TOKEN", "test-service-token-0123456789abcdef")
    monkeypatch.setenv("PDL_PG_DSN", "postgresql+psycopg://pdl:password@localhost/pdl")
    monkeypatch.setenv("PDL_MINIO_ENDPOINT", "http://127.0.0.1:19000")
    monkeypatch.setenv("PDL_MINIO_ACCESS_KEY", "pdl_app")
    monkeypatch.setenv("PDL_MINIO_SECRET_KEY", "test-minio-secret")
    monkeypatch.setenv("PDL_MINIO_BUCKET", "pdl-knowledge")
    get_settings.cache_clear()


def healthy_checks(settings) -> dict[str, str]:
    return {
        "postgres": "ok",
        "minio": "ok",
        "chat_provider": "not_configured",
        "embedding_provider": "not_configured",
    }


def test_internal_health_rejects_missing_and_wrong_tokens(monkeypatch) -> None:
    configure(monkeypatch)
    client = TestClient(app)
    for headers in ({}, {"X-Service-Token": "wrong"}):
        response = client.get("/internal/health", headers=headers)
        assert response.status_code == 401
        assert response.json()["code"] == "UNAUTHORIZED"
        assert response.json()["request_id"]
        assert "test-service-token" not in response.text


def test_internal_health_accepts_token_and_request_id(monkeypatch) -> None:
    configure(monkeypatch)
    monkeypatch.setattr("app.main.run_health_checks", healthy_checks)
    client = TestClient(app)
    response = client.get(
        "/internal/health",
        headers={
            "X-Service-Token": "test-service-token-0123456789abcdef",
            "X-Request-ID": REQUEST_ID,
        },
    )
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == REQUEST_ID
    assert response.json()["request_id"] == REQUEST_ID
    assert response.json()["checks"]["postgres"] == "ok"
    assert response.json()["providers"]["chat"]["status"] == "not_configured"
    assert response.json()["providers"]["chat"]["guidance"]


def test_internal_health_generates_request_id(monkeypatch) -> None:
    configure(monkeypatch)
    monkeypatch.setattr("app.main.run_health_checks", healthy_checks)
    client = TestClient(app)
    response = client.get(
        "/internal/health", headers={"X-Service-Token": "test-service-token-0123456789abcdef"}
    )
    assert response.status_code == 200
    assert response.json()["request_id"] != ""


def test_full_readiness_fails_when_worker_is_stale(monkeypatch) -> None:
    configure(monkeypatch)
    monkeypatch.setattr(
        "app.main.run_health_report",
        lambda settings: {
            "checks": {
                "postgres": "ok",
                "minio": "ok",
                "worker": "stale",
                "disk": "ok",
                "failed_tasks": "ok",
                "backup": "ok",
            },
            "alerts": [
                {
                    "category": "worker",
                    "object_id": "worker-a",
                    "request_id": None,
                    "job_id": None,
                    "worker_id": "worker-a",
                    "message": "Worker 心跳超时",
                }
            ],
            "details": {"workers": []},
        },
    )
    response = TestClient(app).get(
        "/internal/health/ready",
        headers={"X-Service-Token": "test-service-token-0123456789abcdef"},
    )
    assert response.status_code == 503
    assert response.json()["checks"]["worker"] == "stale"
    assert response.json()["alerts"][0]["worker_id"] == "worker-a"


def test_provider_status_is_read_only_and_does_not_expose_credentials(monkeypatch) -> None:
    configure(monkeypatch)
    monkeypatch.setenv("PDL_CHAT_BASE_URL", "https://provider.internal/v1")
    monkeypatch.setenv("PDL_CHAT_API_KEY", "custom-chat-secret")
    monkeypatch.setenv("PDL_CHAT_MODEL", "custom-chat")
    monkeypatch.setenv("PDL_EMBEDDING_BASE_URL", "https://{WorkspaceId}.example.internal/v1")
    monkeypatch.setenv("PDL_EMBEDDING_API_KEY", "custom-embedding-secret")
    monkeypatch.setenv("PDL_EMBEDDING_MODEL", "custom-embedding")
    get_settings.cache_clear()
    reset_provider_results()
    response = TestClient(app).get(
        "/internal/providers/status",
        headers={"X-Service-Token": "test-service-token-0123456789abcdef"},
    )
    assert response.status_code == 200
    providers = response.json()["providers"]
    assert providers["chat"]["status"] == "configured_unverified"
    assert providers["embedding"]["status"] == "placeholder"
    assert "custom-chat-secret" not in response.text
    assert "custom-embedding-secret" not in response.text


def test_liveness_does_not_run_dependency_or_provider_checks(monkeypatch) -> None:
    configure(monkeypatch)

    def forbidden(settings):
        raise AssertionError("liveness must not run dependency checks")

    monkeypatch.setattr("app.main.run_health_checks", forbidden)
    monkeypatch.setattr("app.main.run_health_report", forbidden)
    response = TestClient(app).get(
        "/internal/health/live",
        headers={"X-Service-Token": "test-service-token-0123456789abcdef"},
    )
    assert response.status_code == 200 and response.json()["status"] == "ok"
