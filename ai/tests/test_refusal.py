import app.main  # noqa: F401
from app.chat import RefusalConfig, refusal_content


def test_default_and_blank_refusal_keep_existing_message():
    assert refusal_content(None) == "现有资料不足以回答该问题。"
    assert refusal_content(RefusalConfig()) == "现有资料不足以回答该问题。"
    assert refusal_content(RefusalConfig(message="  ", guide="")) == "现有资料不足以回答该问题。"


def test_single_kb_refusal_appends_optional_plain_text_guide():
    refusal = RefusalConfig(
        message="没有相关制度。<img src=x onerror=alert(1)>",
        guide="  请联系管理员补充资料。  ",
    )
    assert refusal_content(refusal) == (
        "没有相关制度。<img src=x onerror=alert(1)>\n请联系管理员补充资料。"
    )
    assert refusal_content(RefusalConfig(message="没有相关资料", guide="")) == "没有相关资料"
