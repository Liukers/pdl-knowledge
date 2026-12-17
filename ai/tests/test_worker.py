from app.worker import terminal_crash_reason


def test_terminal_crash_reason_without_previous_error():
    assert terminal_crash_reason(None) == "Worker 在最后一次尝试期间崩溃"
    assert terminal_crash_reason("") == "Worker 在最后一次尝试期间崩溃"


def test_terminal_crash_reason_preserves_previous_failure():
    reason = terminal_crash_reason("解析文本超过 2000000 字符预算，请拆分文档")
    assert "Worker 在最后一次尝试期间崩溃" in reason
    assert "预算" in reason
    assert "解析文本超过" in reason
