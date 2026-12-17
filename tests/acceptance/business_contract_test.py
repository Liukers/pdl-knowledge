import json
import re
import unittest
import uuid
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = json.loads((ROOT / "tests/fixtures/contract-examples.json").read_text())


class ContractTest(unittest.TestCase):
    def test_error_examples_match_frozen_http_contract(self):
        expected = {
            "unauthorized": (401, "UNAUTHORIZED"),
            "forbidden": (403, "FORBIDDEN"),
            "not_found": (404, "NOT_FOUND"),
            "validation": (400, "VALIDATION_FAILED"),
            "provider": (502, "PROVIDER_ERROR"),
        }
        self.assertEqual({case["case"] for case in FIXTURE["errors"]}, set(expected))
        for case in FIXTURE["errors"]:
            http, code = expected[case["case"]]
            self.assertEqual(case["http"], http)
            self.assertEqual(set(case["body"]), {"code", "message", "request_id"})
            self.assertEqual(case["body"]["code"], code)
            uuid.UUID(case["body"]["request_id"])

    def test_uuid_and_utc_examples(self):
        request = FIXTURE["normal"]["request"]
        uuid.UUID(request["conversation_id"])
        for kb_id in request["kb_ids"]:
            uuid.UUID(kb_id)
        timestamp = FIXTURE["normal"]["created_at"]
        self.assertTrue(timestamp.endswith("Z"))
        self.assertEqual(datetime.fromisoformat(timestamp.replace("Z", "+00:00")).utcoffset().total_seconds(), 0)

    def test_pagination_shape_and_limits_in_document(self):
        self.assertEqual(set(FIXTURE["pagination"]), {"items", "total", "page", "page_size"})
        document = (ROOT / "docs/business-contract.md").read_text()
        self.assertIn("默认 20，范围 1–100", document)

    def test_roles_and_states_are_frozen(self):
        document = (ROOT / "docs/business-contract.md").read_text()
        for value in FIXTURE["roles"] + FIXTURE["document_states"] + FIXTURE["message_outcomes"]:
            self.assertIn(f"`{value}`", document)

    def test_normal_sse_order_and_real_citation(self):
        events = FIXTURE["normal"]["events"]
        self.assertEqual([event["event"] for event in events], ["meta", "token", "token", "citations", "done"])
        self.assertEqual(events[-1]["data"]["outcome"], "answered")
        uuid.UUID(events[-2]["data"]["items"][0]["chunk_id"])
        self.assertNotIn("[99]", json.dumps(events, ensure_ascii=False))

    def test_cancel_is_done_not_provider_error(self):
        events = FIXTURE["cancelled"]["events"]
        self.assertEqual(events[-1], {"event": "done", "data": {"outcome": "cancelled"}})
        self.assertNotIn("error", [event["event"] for event in events])

    def test_every_compensation_is_durable_and_has_end_states(self):
        cases = FIXTURE["compensation_cases"]
        self.assertEqual(len(cases), 5)
        for case in cases:
            self.assertNotEqual(case["store"], "memory")
            self.assertTrue(case["retry"])
            self.assertTrue(case["terminal"])
            self.assertTrue(case["idempotency"])
        document = (ROOT / "docs/compensation-design.md").read_text()
        self.assertIn("所有补偿任务必须落数据库", document)
        self.assertIn("所有场景均不依赖内存补偿任务", document)

    def test_go_and_python_share_error_field_names(self):
        go = (ROOT / "api/internal/contract/errors.go").read_text()
        python = (ROOT / "ai/app/main.py").read_text()
        for field in ('json:"code"', 'json:"message"', 'json:"request_id"'):
            self.assertIn(field, go)
        for field in ('"code"', '"message"', '"request_id"'):
            self.assertIn(field, python)

    def test_database_constraints_match_idempotency_design(self):
        migration = (ROOT / "ai/migrations/versions/20261202_0001_initial.py").read_text()
        self.assertIn("uq_document_version_document_version", migration)
        self.assertIn("uq_document_chunk_idempotency", migration)
        self.assertIn('op.create_table(\n        "evaluation_run"', migration)

    def test_frontend_constants_match_fixture(self):
        source = (ROOT / "web/src/utils/pdlContract.ts").read_text()
        for name, fixture_name in (
            ("PDL_ROLES", "roles"),
            ("PDL_DOCUMENT_STATES", "document_states"),
            ("PDL_MESSAGE_OUTCOMES", "message_outcomes"),
        ):
            match = re.search(rf"{name} = (\[[^;]+?\]) as const", source, re.DOTALL)
            self.assertIsNotNone(match)
            self.assertEqual(json.loads(match.group(1)), FIXTURE[fixture_name])

    def test_no_secret_fields_in_examples(self):
        serialized = json.dumps(FIXTURE)
        self.assertIsNone(re.search(r"api[_-]?key|service_token|password", serialized, re.IGNORECASE))


if __name__ == "__main__":
    unittest.main()
