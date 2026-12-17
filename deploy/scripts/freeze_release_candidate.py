#!/usr/bin/env python3
import argparse
import hashlib
import json
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def file_entry(relative: str) -> dict:
    path = ROOT / relative
    return {"path": relative, "sha256": sha256_file(path), "bytes": path.stat().st_size}


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def image_digest(reference: str) -> str:
    return subprocess.check_output(
        ["docker", "image", "inspect", reference, "--format", "{{.Id}}"], text=True
    ).strip()


def ai_head() -> str:
    revisions = {}
    parents = set()
    for path in (ROOT / "ai/migrations/versions").glob("*.py"):
        content = path.read_text()
        revision = re.search(r'^revision = "([^"]+)"', content, re.MULTILINE)
        parent = re.search(r'^down_revision = "([^"]+)"', content, re.MULTILINE)
        if revision:
            revisions[revision.group(1)] = path.name
        if parent:
            parents.add(parent.group(1))
    heads = set(revisions) - parents
    if len(heads) != 1:
        raise ValueError(f"AI migration head 不唯一: {sorted(heads)}")
    return next(iter(heads))


def source_group_hash(paths: list[Path]) -> str:
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(str(path.relative_to(ROOT)).encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--chat-alias", required=True)
    parser.add_argument("--chat-snapshot", required=True)
    parser.add_argument("--embedding-model", required=True)
    parser.add_argument("--threshold", required=True)
    parser.add_argument("--ai-image", required=True)
    parser.add_argument("--api-image", required=True)
    parser.add_argument("--web-image", required=True)
    args = parser.parse_args()
    if git("status", "--porcelain"):
        raise SystemExit("冻结前 Git 工作区必须干净")
    for value in (args.chat_alias, args.chat_snapshot, args.embedding_model, args.threshold):
        if not value.strip():
            raise SystemExit("模型别名、快照和阈值不能为空")

    golden_path = ROOT / "tests/golden/questions.json"
    cases = json.loads(golden_path.read_text())
    source_path = ROOT / "tests/fixtures/golden-source.md"
    commit = git("rev-parse", "HEAD")
    images = {}
    for name, reference in (
        ("ai", args.ai_image),
        ("api", args.api_image),
        ("web", args.web_image),
    ):
        images[name] = {
            "reference": reference,
            "digest": image_digest(reference),
            "kind": "local image ID",
        }

    manifest = {
        "schema_version": 1,
        "candidate": args.candidate,
        "created_at": datetime.now(UTC).isoformat(),
        "source_commit": commit,
        "evaluation_code_commit": commit,
        "runtime": {"go": "1.25.8", "node": "22.20.0", "python": "3.12.3"},
        "demo_document": {
            "path": "tests/fixtures/golden-source.md",
            "filename": "golden-source.md",
            "content_sha256": sha256_file(source_path),
            "parser": "markdown",
            "chunker_version": "v1",
            "expected_current_version": 1,
        },
        "golden": {
            "path": "tests/golden/questions.json",
            "version": f"{args.candidate}-golden-v1",
            "raw_sha256": sha256_file(golden_path),
            "canonical_sha256": hashlib.sha256(
                json.dumps(cases, ensure_ascii=False, sort_keys=True).encode()
            ).hexdigest(),
            "case_count": len(cases),
            "answerable_count": sum(case["answerable"] for case in cases),
            "unanswerable_count": sum(not case["answerable"] for case in cases),
            "binding": "document + heading_path + source_text/content_hash -> current chunk_id",
        },
        "models": {
            "chat": {
                "vendor": "aliyun",
                "alias": args.chat_alias,
                "snapshot": args.chat_snapshot,
                "alias_snapshot_relation": (
                    "alias is runtime selection; snapshot is the frozen provider release"
                ),
                "thinking_mode": "disabled",
            },
            "embedding": {
                "provider": "aliyun",
                "model": args.embedding_model,
                "dimensions": 1024,
                "generation": 1,
                "space_id": "00000000-0000-4000-8000-000000000001",
            },
        },
        "prompts": {
            "chat": "chat-v1",
            "rewrite": "rewrite-v1",
            "evaluation": "evaluation-v1",
        },
        "retrieval": {
            "candidate_count": 20,
            "top_k": 8,
            "similarity_threshold": float(args.threshold),
        },
        "provider_request_params": {
            "chat_stream": {
                "model": args.chat_alias,
                "stream": True,
                "enable_thinking": False,
                "stream_options": {"include_usage": True},
                "temperature": "omitted",
            },
            "chat_complete": {"max_tokens": 200, "temperature": "omitted"},
            "embedding": {
                "model": args.embedding_model,
                "dimensions": 1024,
                "encoding_format": "float",
                "batch_max_items": 10,
                "batch_max_chars": 8000,
            },
        },
        "images": images,
        "lockfiles": [
            file_entry(path)
            for path in (
                "api/go.mod",
                "api/go.sum",
                "ai/pyproject.toml",
                "ai/requirements.lock",
                "web/package.json",
                "web/pnpm-lock.yaml",
                "deploy/docker-compose.prod.yml",
                "deploy/nginx-prod.conf",
                "ai/Dockerfile",
                "api/Dockerfile.prod",
                "web/Dockerfile.prod",
            )
        ],
        "migrations": {
            "ai_revision": ai_head(),
            "go_mode": "GORM AutoMigrate at API startup",
            "go_sources_sha256": source_group_hash(
                list((ROOT / "api/models").glob("*.go"))
                + [ROOT / "api/flag/db.go", ROOT / "api/main.go"]
            ),
        },
        "secrets": "not recorded; only environment variable names are used by deployment",
    }
    output = ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"candidate": args.candidate, "source_commit": commit, "output": str(output)}))


if __name__ == "__main__":
    main()
