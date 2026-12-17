import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
runtime = json.loads(Path(sys.argv[1]).read_text())
manifest = json.loads((ROOT / "deploy/release-candidates/recall-v1.json").read_text())
baseline = json.loads((ROOT / "docs/acceptance/recall-v1-consistency.json").read_text())
assert runtime["candidate"] == manifest["candidate"]
if os.environ.get("RECALL_SOURCE_COMMIT"):
    source_commit = os.environ["RECALL_SOURCE_COMMIT"]
elif (
    subprocess.run(
        ["git", "rev-parse", "--is-inside-work-tree"], cwd=ROOT, capture_output=True
    ).returncode
    == 0
):
    source_commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
else:
    source_commit = "snapshot"
assert runtime["source_commit"] == source_commit
assert runtime["image_digests"] == {
    name: item["digest"] for name, item in manifest["images"].items()
}
assert runtime["alembic_revision"] == manifest["migrations"]["ai_revision"]
assert len(runtime["datasets"]) == 2
roles = {item["role"] for item in runtime["datasets"]}
assert roles == {"frozen_tuning_set", "independent_review_set"}

expected_files = {
    "frozen_tuning_set": ("tests/golden/questions.json", "tests/fixtures/golden-source.md"),
    "independent_review_set": ("tests/golden/review.json", "tests/fixtures/review-source.md"),
}
report_sets = []
for dataset in runtime["datasets"]:
    role = dataset["role"]
    golden_path, document_path = expected_files[role]
    cases = json.loads((ROOT / golden_path).read_text())
    assert (
        dataset["document_content_sha256"]
        == hashlib.sha256((ROOT / document_path).read_bytes()).hexdigest()
    )
    assert (
        dataset["golden_raw_sha256"]
        == hashlib.sha256((ROOT / golden_path).read_bytes()).hexdigest()
    )
    assert (
        dataset["golden_canonical_sha256"]
        == hashlib.sha256(
            json.dumps(cases, ensure_ascii=False, sort_keys=True).encode()
        ).hexdigest()
    )
    assert dataset["dataset_content_sha256"] == dataset["golden_canonical_sha256"]
    assert len(dataset["stable_bindings"]) == 30
    assert dataset["status"] == "done"
    assert len(dataset["results"]) == 30
    assert all(item["status"] == "done" for item in dataset["results"])
    answerable = [item for item in dataset["results"] if item["hit"] is not None]
    assert len(answerable) == 20
    recall = sum(bool(item["hit"]) for item in answerable) / len(answerable)
    assert recall == dataset["metrics"]["recall_at_5"]
    assert recall >= 0.85, (role, recall)
    failures = [
        {
            "case_id": item["case_id"],
            "question": item["question"],
            "expected_chunk_ids": item["expected_chunk_ids"],
            "actual_top5_chunk_ids": item["actual_top5_chunk_ids"],
            "outcome": item["outcome"],
            "error": item["error"],
        }
        for item in answerable
        if not item["hit"]
    ]
    for failure in failures:
        assert failure["expected_chunk_ids"]
        assert len(failure["actual_top5_chunk_ids"]) <= 5
    config_hash = hashlib.sha256(
        json.dumps(dataset["config_snapshot"], ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()
    assert config_hash == baseline["config_snapshot_sha256"]
    report_sets.append(
        {
            "role": role,
            "case_count": 30,
            "answerable_count": 20,
            "unanswerable_count": 10,
            "document_content_sha256": dataset["document_content_sha256"],
            "golden_raw_sha256": dataset["golden_raw_sha256"],
            "golden_canonical_sha256": dataset["golden_canonical_sha256"],
            "recall_at_5": recall,
            "recall_at_5_percent": recall * 100,
            "failed_question_count": len(failures),
            "failed_questions": failures,
            "config_snapshot_sha256": config_hash,
            "used_for_tuning": False,
        }
    )
current_tuning = next(item for item in report_sets if item["role"] == "frozen_tuning_set")
current_tuning_metrics = next(
    item for item in runtime["datasets"] if item["role"] == "frozen_tuning_set"
)["metrics"]
evidence = {
    "passed": True,
    "candidate": manifest["candidate"],
    "base_candidate_source_commit": manifest["source_commit"],
    "evaluation_code_commit": manifest["evaluation_code_commit"],
    "acceptance_code_commit": runtime["source_commit"],
    "image_digests": runtime["image_digests"],
    "alembic_revision": runtime["alembic_revision"],
    "parameter_changes": [],
    "changed_fields": [],
    "new_candidate_required": False,
    "tuning_required": False,
    "baseline": baseline["runs"][-1]["metrics"],
    "current_tuning_metrics": current_tuning,
    "comparison_to_baseline": {
        key: current_tuning_metrics[key] - baseline["runs"][-1]["metrics"][key]
        for key in ("recall_at_5", "rejection_rate", "citation_mapping_rate")
    },
    "sets": report_sets,
    "independent_review_used_for_tuning": False,
    "all_failed_questions_include_expected_and_actual_top5": True,
    "threshold": 0.85,
}
evidence["current_tuning_metrics"] = current_tuning_metrics
output_path = (
    Path(os.environ["RECALL_REPORT_OUTPUT"])
    if os.environ.get("RECALL_REPORT_OUTPUT")
    else ROOT / "docs/acceptance/recall-evaluation.json"
)
output_path.parent.mkdir(parents=True, exist_ok=True)
output_path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n")
print(
    "PASS recall frozen and independent evaluation",
    {item["role"]: item["recall_at_5"] for item in report_sets},
)
