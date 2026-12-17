import logging
import uuid

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.errors import APIError
from app.health import run_health_checks, run_health_report
from app.provider_state import provider_snapshots
from app.security import require_service_token

logger = logging.getLogger("pdl.request")
logger.setLevel(logging.INFO)
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
    logger.addHandler(handler)
logger.propagate = False
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID", "")
    try:
        request_id = str(uuid.UUID(request_id))
    except ValueError:
        request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    logger.info("request_id=%s method=%s path=%s", request_id, request.method, request.url.path)
    return response


@app.exception_handler(APIError)
async def api_error_handler(request: Request, error: APIError) -> JSONResponse:
    return JSONResponse(
        status_code=error.status_code,
        content={
            "code": error.code,
            "message": error.message,
            "request_id": request.state.request_id,
        },
    )


@app.get("/internal/health", dependencies=[Depends(require_service_token)])
def internal_health(request: Request) -> dict[str, object]:
    settings = get_settings()
    checks = run_health_checks(settings)
    if checks["postgres"] != "ok" or checks["minio"] != "ok":
        raise APIError(503, "INTERNAL", "AI 依赖健康检查失败")
    return {
        "status": "ok",
        "checks": checks,
        "providers": provider_snapshots(settings),
        "request_id": request.state.request_id,
    }


@app.get("/internal/providers/status", dependencies=[Depends(require_service_token)])
def internal_provider_status(request: Request) -> dict:
    return {"providers": provider_snapshots(get_settings()), "request_id": request.state.request_id}


@app.get("/internal/health/live", dependencies=[Depends(require_service_token)])
def internal_health_live(request: Request) -> dict[str, str]:
    return {"status": "ok", "request_id": request.state.request_id}


@app.get("/internal/health/ready", dependencies=[Depends(require_service_token)])
def internal_health_ready(request: Request):
    report = run_health_report(get_settings())
    critical = ("postgres", "minio", "worker", "disk")
    if any(report["checks"].get(name) != "ok" for name in critical):
        return JSONResponse(
            status_code=503,
            content={
                "status": "not_ready",
                "code": "NOT_READY",
                "message": "AI 完整就绪检查失败",
                "request_id": request.state.request_id,
                **report,
            },
        )
    return {
        "status": "degraded" if report["alerts"] else "ok",
        "request_id": request.state.request_id,
        **report,
    }


from app import chat as chat  # noqa: E402, F401
from app import citation_views as citation_views  # noqa: E402, F401
from app import conversations as conversations  # noqa: E402, F401
from app import documents as documents  # noqa: E402, F401
from app import evaluation_api as evaluation_api  # noqa: E402, F401
from app import feedback as feedback  # noqa: E402, F401
from app import lifecycle as lifecycle  # noqa: E402, F401
from app import observability as observability  # noqa: E402, F401
from app import retrieval_debug as retrieval_debug  # noqa: E402, F401
from app import usage as usage  # noqa: E402, F401
