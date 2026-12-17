import re
import threading
from collections.abc import Mapping

from app.config import Settings

PROVIDER_KINDS = ("chat", "embedding")
_PLACEHOLDERS = {
    "changeme",
    "change-me",
    "change_me",
    "placeholder",
    "your-api-key",
    "your_api_key",
    "your-api-key-here",
    "api-key",
    "api_key",
    "test",
    "test-key",
    "test_api_key",
    "sk-xxx",
    "sk-your-api-key",
    "please-change-me",
}
_RUNTIME: dict[str, tuple[str, str]] = {}
_LOCK = threading.Lock()


def _placeholder(value: str) -> bool:
    normalized = value.strip().lower()
    if normalized in _PLACEHOLDERS:
        return True
    if normalized.startswith("${") or normalized.startswith("<") or "{workspaceid}" in normalized:
        return True
    if "please-change" in normalized or "example.com" in normalized:
        return True
    return bool(re.fullmatch(r"(?:sk-)?(?:x{3,}|\*{3,})", normalized))


def provider_configuration(settings: Settings, kind: str) -> tuple[str, list[str], bool]:
    prefix = f"PDL_{kind.upper()}"
    values = {
        "BASE_URL": getattr(settings, f"{kind}_base_url").strip(),
        "API_KEY": getattr(settings, f"{kind}_api_key").strip(),
        "MODEL": getattr(settings, f"{kind}_model").strip(),
    }
    missing = [f"{prefix}_{name}" for name, value in values.items() if not value]
    if missing:
        return "not_configured", missing, False
    if any(_placeholder(value) for value in values.values()):
        return "placeholder", [], True
    return "configured_unverified", [], False


def record_provider_result(kind: str, success: bool, reason: str = "") -> None:
    if kind not in PROVIDER_KINDS:
        raise ValueError("未知 Provider 类型")
    status = "available" if success else "unavailable"
    safe_reason = reason if re.fullmatch(r"[A-Z_]{3,64}", reason) else ""
    with _LOCK:
        _RUNTIME[kind] = (status, safe_reason)


def reset_provider_results() -> None:
    with _LOCK:
        _RUNTIME.clear()


def provider_snapshot(settings: Settings, kind: str) -> dict:
    status, missing, placeholder = provider_configuration(settings, kind)
    reason = ""
    if status == "not_configured":
        reason = "缺少配置项：" + "、".join(missing)
    elif placeholder:
        reason = "配置仍使用占位符，尚未设置真实值"
    with _LOCK:
        runtime_status, runtime_reason = _RUNTIME.get(kind, ("", ""))
    if status == "configured_unverified" and runtime_status:
        status = runtime_status
        reason = runtime_reason
    prefix = f"PDL_{kind.upper()}"
    if status in ("not_configured", "placeholder"):
        guidance = (
            f"请在 deploy/.env 设置 {prefix}_BASE_URL、{prefix}_API_KEY、"
            f"{prefix}_MODEL，并重启 AI 服务"
        )
    elif status == "configured_unverified":
        reason = "配置已填写，尚未完成真实请求验证"
        guidance = "请执行一次真实轻量请求验证凭证、模型权限和网络；仅填写配置不代表可用"
    elif status == "available":
        reason = "最近一次真实请求已成功"
        guidance = "可用状态来自真实请求结果；后续仍可能受网络、额度和上游服务影响"
    else:
        reason = "最近一次真实请求失败" + (f"（{runtime_reason}）" if runtime_reason else "")
        guidance = "请检查 Provider 网络、凭证、模型权限和余额，修复后重试真实请求"
    result = {
        "status": status,
        "reason": reason,
        "guidance": guidance,
        "model": getattr(settings, f"{kind}_model"),
    }
    if kind == "chat":
        result["vendor"] = settings.chat_vendor
    return result


def provider_snapshots(settings: Settings) -> dict[str, dict]:
    return {kind: provider_snapshot(settings, kind) for kind in PROVIDER_KINDS}


def provider_not_configured_error(snapshots: Mapping[str, dict]) -> tuple[str, str] | None:
    for kind in PROVIDER_KINDS:
        snapshot = snapshots[kind]
        if snapshot["status"] not in ("not_configured", "placeholder"):
            continue
        label = "Chat" if kind == "chat" else "Embedding"
        return (
            "PROVIDER_NOT_CONFIGURED",
            f"{label} Provider 未完成真实配置。{snapshot['guidance']}",
        )
    return None
