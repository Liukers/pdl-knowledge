import re
from collections.abc import Mapping, Sequence

from app.providers.base import ChatProvider, ProviderError

REFERENCES = re.compile(r"它|这个|那个|上面|上述|刚才|前面|其")


class QuestionRewriter:
    def __init__(self, provider: ChatProvider) -> None:
        self.provider = provider
        self.provider_calls = 0

    def rewrite(self, question: str, history: Sequence[Mapping[str, str]]) -> str:
        question = question.strip()
        if not history or not REFERENCES.search(question):
            return question
        recent = list(history[-12:])
        recent.append({"role": "user", "content": question})
        messages = [
            {
                "role": "system",
                "content": "将最后一个问题改写为独立检索问题，只输出改写后的问题，不回答。",
            }
        ] + recent
        try:
            self.provider_calls += 1
            rewritten = self.provider.complete(messages).strip()
            return rewritten if rewritten else question
        except ProviderError:
            return question


def save_rewrite(message, rewritten: str) -> None:
    message.rewritten_question = rewritten
