import asyncio
import json

import pytest

from app.modules.intent.schemas.intent_schema import IntentRequest
from app.modules.intent.services.intent_service import IntentService
from app.modules.page_intent.schemas.page_intent_schema import PageIntentRequest
from app.modules.page_intent.services.page_intent_service import PageIntentService
from tests.fakes.fake_async_llm_provider import FakeLLMProvider

NAMED_EDITS = [
    "thêm 3 dòng vào bảng Tasks",
    "them 3 dong vao bang tasks",
    "Thêm 2 dòng mẫu vào database Chi tiêu",
    "xoá heading Kế hoạch tuần",
    "xoa to-do goi khach",
    "sửa to-do Gọi khách thành Gọi đối tác",
    'đổi heading "Kế hoạch" thành Mục tiêu',
    "tích to-do Gọi khách",
    "tich to-do goi khach",
    "đánh dấu xong to-do Gọi khách",
    "bỏ tích to-do Gọi khách",
]

UNNAMED_OR_FOLLOW_UP = [
    "thêm 2 dòng vào bảng",
    "thêm 2 dòng vào bảng này",
    "thêm 3 dòng nữa",
    "xoá heading",
    "xoá to-do đó",
    "xoá nó",
    "sửa nó thành A",
    "tích cái đó",
    "tích to-do này",
    "xoá heading A và thêm to-do B",
]


def intent_model(intent):
    return FakeLLMProvider([json.dumps({"intent": intent, "writingAction": None, "language": None})] * 2)


def classify(instruction, answer, page_id=None):
    request = IntentRequest(instruction=instruction, currentPageId=page_id)
    return asyncio.run(IntentService(intent_model(answer)).process(request)).result


def page_intent(instruction, page_id=None):
    answer = {"intent": "MODIFY_PAGE", "referenceType": "CURRENT_PAGE", "pageReference": None,
              "instruction": instruction, "needsClarification": False}
    provider = FakeLLMProvider([json.dumps(answer)] * 2)
    request = PageIntentRequest(instruction=instruction, currentPageId=page_id)
    return asyncio.run(PageIntentService(provider).process(request)), provider


@pytest.mark.parametrize("instruction", NAMED_EDITS)
@pytest.mark.parametrize("answer", ["UNCLEAR", "MODIFY_PAGE"])
def test_a_named_edit_without_a_page_asks_which_page(instruction, answer) -> None:
    found = classify(instruction, answer)
    assert (found.intent, found.needsClarification) == ("MODIFY_PAGE", True)


@pytest.mark.parametrize("instruction", UNNAMED_OR_FOLLOW_UP)
def test_an_edit_without_a_name_does_not_ask_which_page(instruction) -> None:
    found = classify(instruction, "MODIFY_PAGE")
    assert (found.intent, found.needsClarification) != ("MODIFY_PAGE", True)


@pytest.mark.parametrize("instruction", NAMED_EDITS)
def test_a_named_edit_without_a_page_is_unresolved_without_the_model(instruction) -> None:
    response, provider = page_intent(instruction)
    assert (response.result.referenceType, response.result.needsClarification) == ("UNRESOLVED", True)
    assert response.model == "block-without-page-v1" and provider.calls == []


@pytest.mark.parametrize("instruction", NAMED_EDITS[:4])
def test_a_named_edit_with_an_open_page_edits_that_page(instruction) -> None:
    assert classify(instruction, "MODIFY_PAGE", page_id="page-1").intent == "MODIFY_PAGE"
    response, _ = page_intent(instruction, page_id="page-1")
    assert response.result.referenceType == "CURRENT_PAGE"
