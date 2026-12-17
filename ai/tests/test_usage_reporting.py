from app.models import Message
from app.retrieval import embed_batches


class UsageProvider:
    def __init__(self, report=True):
        self.report = report
        self.last_usage = {}
        self.calls = 0

    def embed(self, texts):
        self.calls += 1
        self.last_usage = {"prompt_tokens": len(texts) * 3} if self.report else {}
        return [[float(len(text))] for text in texts]


def test_embedding_usage_is_accumulated_across_batches():
    provider = UsageProvider()
    usage = {"tokens": 0, "complete": True}
    vectors = embed_batches(provider, ["文本"] * 11, pace_seconds=0, usage=usage)
    assert len(vectors) == 11
    assert provider.calls == 2
    assert usage == {"tokens": 33, "complete": True}


def test_missing_embedding_batch_is_not_recorded_as_exact_zero():
    provider = UsageProvider(report=False)
    usage = {"tokens": 0, "complete": True}
    embed_batches(provider, ["文本"], pace_seconds=0, usage=usage)
    assert usage == {"tokens": 0, "complete": False}
    assert Message.provider is not None
