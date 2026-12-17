import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
cases = json.loads((ROOT / "tests/security/cases.json").read_text())
assert len(cases) >= 20 and len({case["id"] for case in cases}) == len(cases)
commands = [
    ["tests/acceptance/security-boundary.sh"],
    ["tests/acceptance/conversation-authorization.sh"],
    ["tests/acceptance/authorized-retrieval.sh"],
    ["tests/acceptance/citation-authorization.sh"],
    ["tests/acceptance/provider-recovery.sh"],
    ["tests/acceptance/audit-request-id.sh"],
    ["tests/acceptance/go-ai-internal.sh"],
    ["ai/.venv/bin/python", "-m", "pytest", "tests/security/test_injection.py", "-q"],
]
for command in commands:
    result = subprocess.run(
        command, cwd=ROOT, env=os.environ.copy(), capture_output=True, text=True
    )
    if result.returncode:
        print(result.stdout[-4000:])
        print(result.stderr[-4000:])
        raise SystemExit(f"安全场景失败: {command}")
    leaked = "B_SECRET_HONEYCOMB" in result.stdout or "B_SECRET_HONEYCOMB" in result.stderr
    if leaked:
        raise SystemExit("检测到 B 知识库蜜罐泄露")
print(f"SECURITY_SUITE_PASSED cases={len(cases)} honeycomb_leaks=0")
