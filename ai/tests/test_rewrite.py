from app.providers.base import ProviderError
from app.rewrite import QuestionRewriter


class Provider:
    def __init__(self, result="独立问题"):
        self.result = result
        self.calls = 0

    def complete(self, messages):
        self.calls += 1
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def test_first_and_obvious_independent_questions_skip_provider():
    provider = Provider()
    rewriter = QuestionRewriter(provider)
    assert rewriter.rewrite("年假多少天？", []) == "年假多少天？"
    assert (
        rewriter.rewrite("年假多少天？", [{"role": "user", "content": "旧问题"}]) == "年假多少天？"
    )
    assert provider.calls == 0


def test_pronoun_uses_only_six_history_turns():
    provider = Provider()
    history = []
    for index in range(8):
        history.extend(
            [
                {"role": "user", "content": f"问题{index}"},
                {"role": "assistant", "content": f"回答{index}"},
            ]
        )
    assert QuestionRewriter(provider).rewrite("它怎么规定？", history) == "独立问题"
    assert provider.calls == 1


def test_empty_and_provider_failure_fall_back_to_original():
    for result in ("", ProviderError("X", "failure")):
        rewriter = QuestionRewriter(Provider(result))
        assert (
            rewriter.rewrite("它怎么规定？", [{"role": "user", "content": "年假制度"}])
            == "它怎么规定？"
        )
