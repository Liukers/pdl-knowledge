import math

import pytest

from app.providers import (
    ChatProvider,
    EmbeddingProvider,
    FakeChatProvider,
    FakeEmbeddingProvider,
    FakeFault,
    ProviderError,
)

MESSAGES = [{"role": "user", "content": "员工年假如何计算？"}]


def test_fake_providers_implement_business_interfaces_without_keys():
    chat = FakeChatProvider()
    embedding = FakeEmbeddingProvider()
    assert isinstance(chat, ChatProvider)
    assert isinstance(embedding, EmbeddingProvider)
    assert chat.provider_mode == embedding.provider_mode == "fake"
    assert not chat.quality_metrics_eligible
    assert not embedding.quality_metrics_eligible


def test_fake_chat_is_deterministic_across_instances():
    assert list(FakeChatProvider().stream_chat(MESSAGES)) == list(
        FakeChatProvider().stream_chat(MESSAGES)
    )


def test_fake_chat_preserves_controlled_chunk_order():
    chunks = ["第一", "第二", "第三"]
    assert list(FakeChatProvider(chunks=chunks).stream_chat(MESSAGES)) == chunks


@pytest.mark.parametrize(
    ("fault", "code", "status"),
    [
        (FakeFault.TIMEOUT, "PROVIDER_TIMEOUT", 502),
        (FakeFault.RATE_LIMIT, "PROVIDER_RATE_LIMIT", 429),
        (FakeFault.NON_200, "PROVIDER_HTTP_500", 500),
        (FakeFault.EMPTY_RESPONSE, "PROVIDER_EMPTY_RESPONSE", 502),
    ],
)
def test_fake_chat_fault_switches(fault, code, status):
    with pytest.raises(ProviderError) as error:
        list(FakeChatProvider(fault=fault).stream_chat(MESSAGES))
    assert error.value.code == code
    assert error.value.http_status == status


def test_fake_chat_stream_interrupts_after_controlled_chunks():
    stream = FakeChatProvider(
        chunks=["a", "b", "c"], fault=FakeFault.STREAM_INTERRUPT, interrupt_after=2
    ).stream_chat(MESSAGES)
    assert next(stream) == "a"
    assert next(stream) == "b"
    with pytest.raises(ProviderError, match="模拟流中断") as error:
        next(stream)
    assert error.value.code == "PROVIDER_STREAM_INTERRUPT"


def test_fake_embedding_is_deterministic_normalized_1024_dimensional():
    first = FakeEmbeddingProvider().embed(["制度文本"])
    second = FakeEmbeddingProvider().embed(["制度文本"])
    assert first == second
    assert len(first) == 1
    assert len(first[0]) == 1024
    assert math.isclose(sum(value * value for value in first[0]), 1.0, rel_tol=1e-12)


def test_fake_embedding_preserves_batch_order():
    provider = FakeEmbeddingProvider()
    batch = provider.embed(["甲", "乙"])
    assert batch == [provider.embed(["甲"])[0], provider.embed(["乙"])[0]]
    assert provider.embed([]) == []


def test_fake_embedding_rejects_wrong_dimensions():
    with pytest.raises(ProviderError) as error:
        FakeEmbeddingProvider(fault=FakeFault.WRONG_DIMENSIONS).embed(["文本"])
    assert error.value.code == "PROVIDER_INVALID_DIMENSIONS"


def test_fake_embedding_enforces_batch_limit():
    with pytest.raises(ProviderError) as error:
        FakeEmbeddingProvider().embed(["文本"] * 11)
    assert error.value.code == "PROVIDER_BATCH_TOO_LARGE"


@pytest.mark.parametrize(
    "fault", [FakeFault.TIMEOUT, FakeFault.RATE_LIMIT, FakeFault.NON_200, FakeFault.EMPTY_RESPONSE]
)
def test_fake_embedding_fault_switches(fault):
    with pytest.raises(ProviderError):
        FakeEmbeddingProvider(fault=fault).embed(["文本"])
