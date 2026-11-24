import asyncio

import pytest

from app.core.exceptions import DraftNotDoneError
from app.modules.modification_planner.services.modification_planner_service import ModificationPlannerService
from app.modules.page_intent.schemas.page_intent_schema import PageIntentRequest
from app.modules.page_intent.services.page_intent_service import PageIntentService
from tests.fakes.fake_async_llm_provider import FakeLLMProvider
from tests.test_modification_planner_service import make_request

PAGE_ID = "00000000-0000-4000-8000-000000000001"
TITLE = "Hội họp tuần"


def page_instruction(text: str) -> str | None:
    provider = FakeLLMProvider([])
    found = asyncio.run(PageIntentService(provider).process(
        PageIntentRequest(instruction=text, currentPageId=PAGE_ID, pageTitles=[TITLE])))
    assert provider.calls == []
    return found.result.instruction


@pytest.mark.parametrize(("text", "instruction"), [
    ("thêm việc A vào trang Hội họp tuần; xoá B", "thêm việc A; xoá B"),
    ("thêm việc A vào trang Hội họp tuần, xoá B", "thêm việc A; xoá B"),
    ("thêm việc A vào trang Hội họp tuần. Xoá B", "thêm việc A; Xoá B"),
    ("thêm việc A vào trang Hội họp tuần; thêm việc B", "thêm việc A; thêm việc B"),
    ("thêm việc A vào trang Hội họp tuần, thêm việc B", "thêm việc A; thêm việc B"),
    ("thêm việc A vào trang Hội họp tuần, sửa B thành C", "thêm việc A; sửa B thành C"),
])
def test_two_clauses_keep_a_separator_and_are_refused(text: str, instruction: str) -> None:
    assert page_instruction(text) == instruction
    provider = FakeLLMProvider([])
    with pytest.raises(DraftNotDoneError):
        asyncio.run(ModificationPlannerService(provider).process(make_request(instruction)))
    assert provider.calls == []


@pytest.mark.parametrize(("text", "instruction"), [
    ("vào trang Hội họp tuần, thêm việc A", "thêm việc A"),
    ("thêm việc A vào trang Hội họp tuần", "thêm việc A"),
])
def test_one_clause_unchanged(text: str, instruction: str) -> None:
    assert page_instruction(text) == instruction
