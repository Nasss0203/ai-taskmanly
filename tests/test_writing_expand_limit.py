import asyncio

import pytest

from app.core.exceptions import WritingNotDoneError
from app.modules.writing.schemas import WritingAction, WritingRequest
from app.modules.writing.services import WritingService
from app.modules.writing.services.writing_check import PROBLEMS, writing_problem
from tests.fakes.fake_async_llm_provider import FakeLLMProvider

SOURCE = "Làm việc từ xa giúp tiết kiệm thời gian đi lại."
SHORT_SOURCE = "Nhóm xong."
GOOD = "Làm việc từ xa giúp mọi người tiết kiệm thời gian đi lại mỗi ngày giữa nhà và nơi làm việc."


@pytest.mark.parametrize(("source", "size", "problem"), [
    (SOURCE, 141, None),
    (SOURCE, 142, "expand_too_long"),
    (SHORT_SOURCE, 120, None),
    (SHORT_SOURCE, 121, "expand_too_long"),
])
def test_an_expansion_longer_than_the_cap_is_too_long(source: str, size: int, problem: str | None) -> None:
    assert len(source) in (47, 10)
    assert writing_problem(WritingAction.EXPAND, source, "ý" * size, None) == problem


def test_a_too_long_expansion_is_written_again_with_the_reason() -> None:
    provider = FakeLLMProvider(["ý" * 200, GOOD])
    response = asyncio.run(WritingService(llm_provider=provider).process(
        WritingRequest(action=WritingAction.EXPAND, text=SOURCE)))
    assert response.result == GOOD
    assert len(provider.calls) == 2
    assert PROBLEMS["expand_too_long"] in provider.calls[1]["system_prompt"]


def test_an_expansion_too_long_twice_is_not_done() -> None:
    provider = FakeLLMProvider(["ý" * 200] * 2)
    with pytest.raises(WritingNotDoneError):
        asyncio.run(WritingService(llm_provider=provider).process(
            WritingRequest(action=WritingAction.EXPAND, text=SOURCE)))
    assert len(provider.calls) == 2
