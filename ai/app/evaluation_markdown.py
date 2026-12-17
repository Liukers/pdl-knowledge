import html
from collections.abc import Iterable
from datetime import datetime
from typing import Any

UNKNOWN = "未记录"


def text(value: Any) -> str:
    if value is None or value == "":
        return UNKNOWN
    if isinstance(value, datetime):
        value = value.isoformat()
    normalized = str(value).replace("\r\n", " / ").replace("\n", " / ").replace("\r", " / ")
    escaped = html.escape(normalized, quote=True)
    return (
        escaped.replace("\\", "\\\\")
        .replace("|", "\\|")
        .replace("`", "\\`")
        .replace("*", "\\*")
        .replace("_", "\\_")
        .replace("[", "\\[")
        .replace("]", "\\]")
    )


def number(value: Any, suffix: str = "") -> str:
    if value is None:
        return UNKNOWN
    return f"{value}{suffix}"


def percent(value: Any) -> str:
    if value is None:
        return UNKNOWN
    return f"{float(value) * 100:.2f}%"


def boolean(value: Any, unknown: str = UNKNOWN) -> str:
    if value is None:
        return unknown
    return "是" if value else "否"


def source_for(case: dict, filename: str) -> str:
    if not case.get("answerable"):
        return "不适用"
    heading = " / ".join(str(item) for item in case.get("heading_path") or [])
    return f"{filename}（{heading or '未分章节'}）"


def build_evaluation_markdown(run, dataset, document, results: Iterable) -> str:
    snapshot = run.config_snapshot or {}
    space = snapshot.get("embedding_space") or {}
    metrics = run.metrics or {}
    cases = {case["id"]: case for case in (dataset.cases if dataset else [])}
    results = list(results)
    filename = document.filename if document else UNKNOWN
    lines = [
        "# PDL Knowledge 评测报告",
        "",
        "## 运行信息",
        "",
        "| 项目 | 值 |",
        "| --- | --- |",
        f"| 运行状态 | {text(run.status)} |",
        f"| 创建时间 | {text(run.created_at)} |",
        f"| 完成时间 | {text(run.completed_at)} |",
        f"| 标准文档 | {text(filename)} |",
        f"| 文档版本 | {text(snapshot.get('document_version'))} |",
        f"| 金标准版本 | {text(dataset.version if dataset else None)} |",
        f"| 金标准内容 SHA-256 | {text(dataset.content_sha256 if dataset else None)} |",
        f"| 用例总数 | {len(results)} |",
        "",
        "## 配置快照",
        "",
        "| 项目 | 值 |",
        "| --- | --- |",
        f"| Chat 模型 | {text(snapshot.get('chat_model'))} |",
        f"| Chat Provider | {text(snapshot.get('chat_vendor'))} |",
        f"| Chat 思考模式 | {text(snapshot.get('chat_thinking_mode'))} |",
        f"| Embedding 模型 | {text(space.get('model'))} |",
        f"| Embedding Provider | {text(space.get('provider'))} |",
        f"| 向量维度 | {text(space.get('dimensions'))} |",
        f"| 向量空间代次 | {text(space.get('generation'))} |",
        f"| 切分器版本 | {text(snapshot.get('chunker_version'))} |",
        f"| 提示词版本 | {text(snapshot.get('prompt_version'))} |",
        f"| 候选数 | {text(snapshot.get('candidate_count'))} |",
        f"| Top K | {text(snapshot.get('top_k'))} |",
        f"| 相似度阈值 | {text(space.get('similarity_threshold'))} |",
        "",
        "## 质量与延迟",
        "",
        "| 指标 | 值 |",
        "| --- | --- |",
        f"| Recall@5 | {percent(metrics.get('recall_at_5'))} |",
        f"| 无依据拒答率 | {percent(metrics.get('rejection_rate'))} |",
        f"| 引用映射正确率 | {percent(metrics.get('citation_mapping_rate'))} |",
        f"| 平均首 Token 延迟 | {number(metrics.get('avg_first_token_latency_ms'), ' ms')} |",
        f"| 平均总延迟 | {number(metrics.get('avg_latency_ms'), ' ms')} |",
        "",
        "## 全部用例",
        "",
        "| 用例 | 问题 | 可回答 | 状态 | 命中 | 结果 | 引用正确 | 首 Token | 总延迟 | 来源 |",
        "| --- | --- | --- | --- | --- | --- | --- | ---: | ---: | --- |",
    ]
    for result in results:
        case = cases.get(result.case_id, {})
        answerable = case.get("answerable")
        lines.append(
            "| "
            + " | ".join(
                [
                    text(result.case_id),
                    text(case.get("question")),
                    boolean(answerable),
                    text(result.status),
                    boolean(result.hit, "不适用" if answerable is False else UNKNOWN),
                    text(result.outcome),
                    boolean(result.citation_correct),
                    number(result.first_token_latency_ms, " ms"),
                    number(result.latency_ms, " ms"),
                    text(source_for(case, filename) if case else None),
                ]
            )
            + " |"
        )
    lines.extend(["", "## 失败用例下钻", ""])
    failures = [item for item in results if item.status == "failed" or item.error]
    if not failures:
        lines.extend(["无失败用例。", ""])
    else:
        lines.extend(["| 用例 | 状态 | 失败原因 |", "| --- | --- | --- |"])
        for result in failures:
            lines.append(
                f"| {text(result.case_id)} | {text(result.status)} | {text(result.error)} |"
            )
        lines.append("")
    lines.extend(
        [
            "说明：来源仅展示标准文档名与章节路径；历史运行未保存的值标为“未记录”，不作补造。",
            "",
        ]
    )
    return "\n".join(lines)
