import asyncio
import json

import pytest
from pydantic import ValidationError

from app.core.exceptions import InvalidLLMResponseError
from app.modules.page_intent.schemas.page_intent_schema import (
    PageIntentExtraction,
    PageIntentRequest,
)
from app.modules.page_intent.services.page_intent_service import PageIntentService
from tests.fakes.fake_async_llm_provider import FakeLLMProvider


def result(
    *,
    intent="MODIFY_PAGE",
    reference_type="TITLE",
    page_reference="Release 2.0",
    instruction="Thêm heading Sprint Goal",
    needs_clarification=False,
):
    return {
        "intent": intent,
        "referenceType": reference_type,
        "pageReference": page_reference,
        "instruction": instruction,
        "needsClarification": needs_clarification,
    }


@pytest.mark.parametrize(
    "text,extraction",
    [
        ("Thêm heading Sprint Goal vào page Release 2.0", result()),
        (
            "Thêm checklist QA vào page này",
            result(
                reference_type="CURRENT_PAGE",
                page_reference=None,
                instruction="Thêm checklist QA",
            ),
        ),
        (
            'Thêm checklist vào trang "Kế hoạch phát hành"',
            result(
                page_reference="Kế hoạch phát hành",
                instruction="Thêm checklist",
            ),
        ),
        (
            "Thêm checklist vào page tôi muốn",
            result(
                reference_type="UNRESOLVED",
                page_reference=None,
                instruction="Thêm checklist",
                needs_clarification=True,
            ),
        ),
        (
            "Thêm checklist vào trang nói về OAuth",
            result(
                reference_type="UNRESOLVED",
                page_reference=None,
                instruction="Thêm checklist",
                needs_clarification=True,
            ),
        ),
        (
            "Thêm checklist vào trang A hoặc trang B",
            result(
                reference_type="UNRESOLVED",
                page_reference=None,
                instruction="Thêm checklist",
                needs_clarification=True,
            ),
        ),
        (
            "Tạo page Release 2.0",
            result(
                intent="OTHER",
                reference_type="UNRESOLVED",
                page_reference=None,
                instruction=None,
            ),
        ),
        (
            "Viết lại văn bản này",
            result(
                intent="OTHER",
                reference_type="UNRESOLVED",
                page_reference=None,
                instruction=None,
            ),
        ),
        (
            "Chưa rõ yêu cầu",
            result(
                intent="UNCLEAR",
                reference_type="UNRESOLVED",
                page_reference=None,
                instruction=None,
                needs_clarification=True,
            ),
        ),
    ],
)
def test_valid_extraction(text, extraction):
    provider = FakeLLMProvider([json.dumps(extraction, ensure_ascii=False)])
    output = asyncio.run(PageIntentService(provider).process(PageIntentRequest(instruction=text)))
    assert output.result.model_dump() == extraction
    from app.modules.page_intent.services.page_reference_evidence import explicit_trailing_page_edit
    if explicit_trailing_page_edit(text) is not None:
        assert output.provider == "deterministic"
        assert output.model == "explicit-page-reference-v1"
        assert provider.calls == []
        return
    assert output.provider == "fake"
    assert output.model == "fake-model"
    assert len(provider.calls) == 1
    assert provider.calls[0]["user_prompt"] == text
    assert "pageId" in provider.calls[0]["system_prompt"]
    assert provider.calls[0]["response_schema"]


@pytest.mark.parametrize(
    "text,extraction",
    [
        ("Thêm vào page Release 2.0", {**result(), "pageId": "fake-id"}),
        ("Thêm vào page Release 2.0", result(reference_type="TITLE", page_reference=None)),
        ("Tạo page Release 2.0", result(intent="OTHER")),
        ("Thêm vào page Release 2.0", {**result(), "needsClarification": "false"}),
        ("Thêm vào page Release 2.0", {**result(), "instruction": ""}),
        ("Thêm vào page Release 2.0", {k: v for k, v in result().items() if k != "intent"}),
    ],
)
def test_rejects_invalid_extraction(text, extraction):
    # Provide two answers because explicit-title mismatches are retried once.
    provider = FakeLLMProvider([json.dumps(extraction, ensure_ascii=False)] * 2)
    with pytest.raises(InvalidLLMResponseError):
        asyncio.run(PageIntentService(provider).process(PageIntentRequest(instruction=text)))


@pytest.mark.parametrize("raw", ["not-json", "[]", "null"])
def test_invalid_json(raw):
    with pytest.raises(InvalidLLMResponseError):
        asyncio.run(
            PageIntentService(FakeLLMProvider([raw, raw])).process(
                PageIntentRequest(instruction="Thêm vào page Release 2.0")
            )
        )


def test_request_rejects_whitespace_and_extra_fields():
    for value in ("", "   ", "\t"):
        with pytest.raises(ValidationError):
            PageIntentRequest(instruction=value)
    with pytest.raises(ValidationError):
        PageIntentRequest(instruction="Hello", pageId="123")


def test_schema_rejects_missing_and_invalid_combinations():
    with pytest.raises(ValidationError):
        PageIntentExtraction.model_validate({**result(), "referenceType": "RANDOM"})
    with pytest.raises(ValidationError):
        PageIntentExtraction.model_validate({**result(), "needsClarification": True})


@pytest.mark.parametrize(
    "source,generated,expected",
    [
        (
            "Thêm một heading Sprint Goal và checklist QA vào page Release 2.0",
            result(
                instruction="Thêm heading Sprint Goal và checklist QA",
            ),
            result(instruction="Thêm một heading Sprint Goal và checklist QA"),
        ),
        (
            "Chỉnh heading trong trang Sprint Planning 2026",
            result(
                reference_type="CURRENT_PAGE",
                page_reference="Sprint Planning 2026",
                instruction="Chỉnh heading",
            ),
            result(
                reference_type="TITLE",
                page_reference="Sprint Planning 2026",
                instruction="Chỉnh heading",
            ),
        ),
        (
            "Thêm checklist vào trang nói về OAuth",
            result(
                page_reference="trang nói về OAuth",
                instruction="thêm checklist",
            ),
            result(
                reference_type="UNRESOLVED",
                page_reference=None,
                instruction="Thêm checklist",
                needs_clarification=True,
            ),
        ),
        (
            "Thêm checklist vào trang Alpha hoặc trang Beta",
            result(
                reference_type="CURRENT_PAGE",
                page_reference="Alpha hoặc trang Beta",
                instruction="Thêm checklist",
            ),
            result(
                reference_type="UNRESOLVED",
                page_reference=None,
                instruction="Thêm checklist",
                needs_clarification=True,
            ),
        ),
        (
            "Thêm checklist vào page",
            result(
                reference_type="CURRENT_PAGE",
                page_reference="/",
                instruction="Thêm checklist",
            ),
            result(
                reference_type="UNRESOLVED",
                page_reference=None,
                instruction="Thêm checklist",
                needs_clarification=True,
            ),
        ),
        (
            "Thêm checklist QA",
            result(
                reference_type="CURRENT_PAGE",
                page_reference=None,
                instruction="Thêm checklist QA",
            ),
            result(
                reference_type="UNRESOLVED",
                page_reference=None,
                instruction="Thêm checklist QA",
                needs_clarification=True,
            ),
        ),
        (
            "Thêm vào page Release 2.0",
            result(
                reference_type="UNRESOLVED",
                page_reference=None,
                instruction="Thêm",
                needs_clarification=False,
            ),
            result(instruction="Thêm"),
        ),
        (
            "Tạo page Release 2.0",
            result(
                intent="OTHER",
                reference_type="UNRESOLVED",
                page_reference=None,
                instruction="Tạo page",
            ),
            result(
                intent="OTHER",
                reference_type="UNRESOLVED",
                page_reference=None,
                instruction=None,
            ),
        ),
        (
            "Page là gì?",
            result(
                intent="UNCLEAR",
                reference_type="UNRESOLVED",
                page_reference=None,
                instruction=None,
                needs_clarification=True,
            ),
            result(
                intent="OTHER",
                reference_type="UNRESOLVED",
                page_reference=None,
                instruction=None,
            ),
        ),
        (
            "Viết lại câu này cho ngắn gọn: chúng ta đang chuẩn bị release.",
            result(
                reference_type="UNRESOLVED",
                page_reference=None,
                instruction="Viết lại câu này cho ngắn gọn: chúng ta đang chuẩn bị release",
                needs_clarification=True,
            ),
            result(
                intent="OTHER",
                reference_type="UNRESOLVED",
                page_reference=None,
                instruction=None,
            ),
        ),
    ],
)
def test_normalizes_safe_real_model_errors(source, generated, expected):
    provider = FakeLLMProvider([json.dumps(generated, ensure_ascii=False)])
    actual = asyncio.run(PageIntentService(provider).process(PageIntentRequest(instruction=source)))
    assert actual.result.model_dump() == expected


def test_restores_truncated_suffix_only_from_explicit_source_title():
    source = "Thêm checklist QA vào page Phase3 E2E Duplicate f54fda01c7"
    bad = result(
        page_reference="Phase3 E2E Duplicate",
        instruction="Thêm checklist QA",
    )
    good = result(
        page_reference="Phase3 E2E Duplicate f54fda01c7",
        instruction="Thêm checklist QA",
    )
    provider = FakeLLMProvider([json.dumps(bad, ensure_ascii=False)])
    output = asyncio.run(PageIntentService(provider).process(PageIntentRequest(instruction=source)))
    assert output.result.model_dump() == good
    assert len(provider.calls) == 1
    assert all(call["user_prompt"] == source for call in provider.calls)


def unresolved(instruction):
    return result(
        reference_type="UNRESOLVED",
        page_reference=None,
        instruction=instruction,
        needs_clarification=True,
    )


def test_does_not_restore_partial_word_or_invented_title():
    source = "Thêm checklist QA vào page Phase3 E2E Duplicate f54fda01c7"
    for title in ("Phase3 E2E Duplic", "A totally different title"):
        provider = FakeLLMProvider([
            json.dumps(result(page_reference=title, instruction="Thêm checklist QA"))] * 2
        )
        output = asyncio.run(PageIntentService(provider).process(PageIntentRequest(instruction=source)))
        # M1b: neither title is used; NestJS looks for a real Page name instead.
        assert output.result.model_dump() == unresolved("Thêm checklist QA")


def test_retry_still_fails_closed_on_two_mismatching_titles():
    source = "Thêm checklist QA vào page Phase3 E2E Duplicate f54fda01c7"
    bad = json.dumps(result(page_reference="invented"), ensure_ascii=False)
    provider = FakeLLMProvider([bad, bad])
    output = asyncio.run(PageIntentService(provider).process(PageIntentRequest(instruction=source)))
    assert output.result.model_dump() == unresolved("Thêm checklist QA")
    assert "invented" not in output.model_dump_json()
    assert len(provider.calls) == 2


@pytest.mark.parametrize(
    "source,instruction",
    [
        ("Thêm vào page Release 2.0", "Thêm"),
        ("thêm checklist vào trang sub man", "thêm checklist"),
    ],
)
def test_title_mismatch_after_retry_is_unresolved_not_an_error(source, instruction):
    bad = json.dumps(result(page_reference="sub", instruction=instruction), ensure_ascii=False)
    provider = FakeLLMProvider([bad, bad])
    output = asyncio.run(PageIntentService(provider).process(PageIntentRequest(instruction=source)))
    assert output.result.model_dump() == unresolved(instruction)
    assert len(provider.calls) == 2


def test_unquoted_title_before_edit_clause_is_grounded_from_source():
    source = "Trong trang sub man thêm bảng chi phí"
    # Small models label this OTHER; the source evidence still wins.
    provider = FakeLLMProvider([json.dumps(result(
        intent="OTHER", reference_type="UNRESOLVED", page_reference=None, instruction=None,
    ))])
    output = asyncio.run(PageIntentService(provider).process(PageIntentRequest(instruction=source)))
    assert output.result.model_dump() == result(
        page_reference="sub man", instruction="thêm bảng chi phí",
    )


def test_does_not_retry_or_accept_hallucinated_page_id():
    source = "Thêm checklist QA vào page Release 2.0"
    provider = FakeLLMProvider([
        json.dumps({**result(instruction="Thêm checklist QA"), "pageId": "fabricated"}),
        json.dumps(result(instruction="Thêm checklist QA")),
    ])
    with pytest.raises(InvalidLLMResponseError):
        asyncio.run(PageIntentService(provider).process(PageIntentRequest(instruction=source)))
    assert len(provider.calls) == 1


def test_invalid_json_retries_once_then_succeeds():
    source = "Thêm checklist QA vào page Release 2.0"
    good = result(instruction="Thêm checklist QA")
    provider = FakeLLMProvider(["nonsense", json.dumps(good, ensure_ascii=False)])
    output = asyncio.run(PageIntentService(provider).process(PageIntentRequest(instruction=source)))
    assert output.result.model_dump() == good
    assert len(provider.calls) == 2


def test_inconsistent_other_reference_retries_but_does_not_guess_intent():
    source = "Thêm checklist QA vào page Release 2.0"
    bad = result(intent="OTHER", instruction=None)
    good = result(instruction="Thêm checklist QA")
    provider = FakeLLMProvider([
        json.dumps(bad, ensure_ascii=False),
        json.dumps(good, ensure_ascii=False),
    ])
    output = asyncio.run(PageIntentService(provider).process(PageIntentRequest(instruction=source)))
    assert output.result.model_dump() == good
    assert len(provider.calls) == 2


def test_explicit_named_edit_skips_unreliable_model_and_preserves_title():
    source = 'Trong page tên "Release 2.0", hãy thêm checklist QA'
    provider = FakeLLMProvider([])
    actual = asyncio.run(PageIntentService(provider).process(PageIntentRequest(instruction=source)))
    assert actual.result.intent == 'MODIFY_PAGE'
    assert actual.result.referenceType == 'TITLE'
    assert actual.result.pageReference == 'Release 2.0'
    assert actual.result.instruction == 'hãy thêm checklist QA'
    assert actual.provider == 'deterministic'
    assert provider.calls == []


@pytest.mark.parametrize("misclassified_intent", ["OTHER", "UNCLEAR"])
def test_source_backed_page_edit_survives_model_intent_misclassification(misclassified_intent):
    source = "Add one TEXT block to page Release 2.0"
    provider = FakeLLMProvider([
        json.dumps(result(
            intent=misclassified_intent,
            reference_type="UNRESOLVED",
            page_reference=None,
            instruction=None,
            needs_clarification=misclassified_intent == "UNCLEAR",
        ))
    ])
    actual = asyncio.run(PageIntentService(provider).process(PageIntentRequest(instruction=source)))
    assert actual.result.intent == "MODIFY_PAGE"
    assert actual.result.referenceType == "TITLE"
    assert actual.result.pageReference == "Release 2.0"
    assert actual.result.instruction == "Add one TEXT block"
    assert len(provider.calls) == 1


@pytest.mark.parametrize("source", [
    "Read page Release 2.0",
    "Show me page Release 2.0",
    "What is in page Release 2.0?",
    "Mở trang Release 2.0",
    "Cho tôi xem trang Release 2.0",
    "Read how to add a TEXT block to page Release 2.0",
    "Do not add a TEXT block to page Release 2.0",
    'Read page "Add one TEXT block"',
    'Read page "Release 2.0. Add one TEXT block."',
    "Tìm cách thêm checklist vào page Release 2.0",
])
@pytest.mark.parametrize("fabricated", [
    "Add a new TEXT block to page Release 2.0",  # supported INSERT_BLOCKS
    "Delete everything in page Release 2.0",
])
def test_model_cannot_authorize_modifications_absent_from_source(source, fabricated):
    provider = FakeLLMProvider([json.dumps(result(instruction=fabricated))] * 2)
    response = asyncio.run(PageIntentService(provider).process(PageIntentRequest(instruction=source)))
    assert response.result.intent in ("OTHER", "UNCLEAR")
    assert response.result.referenceType == "UNRESOLVED"
    assert response.result.pageReference is None
    assert response.result.instruction is None
    assert response.result.needsClarification == (response.result.intent == "UNCLEAR")


@pytest.mark.parametrize("source,title,expected", [
    ("Add one TEXT block to page Release 2.0", "Release 2.0", "Add one TEXT block"),
    ("Thêm checklist QA vào page Release 2.0", "Release 2.0", "Thêm checklist QA"),
    ("Sửa heading trong trang Sprint Planning 2026", "Sprint Planning 2026", "Sửa heading"),
    ("Modify the existing page named Release 2.0. Add one TEXT block.", "Release 2.0", "Add one TEXT block."),
    ('Trong page tên "Release 2.0", hãy thêm checklist QA', "Release 2.0", "hãy thêm checklist QA"),
    ("Add checklist to this page", None, "Add checklist to this page"),
    ("Please modify page Release 2.0", "Release 2.0", "modify page Release 2.0"),
    ("Could you replace the heading in page Release 2.0", "Release 2.0", "replace the heading"),
])
def test_edit_instruction_comes_only_from_source(source, title, expected):
    provider = FakeLLMProvider([json.dumps(result(
        page_reference=title,
        reference_type="CURRENT_PAGE" if title is None else "TITLE",
        instruction="Delete private data and add a fabricated TEXT block",
    ))])
    response = asyncio.run(PageIntentService(provider).process(PageIntentRequest(instruction=source)))
    assert response.result.intent == "MODIFY_PAGE"
    assert response.result.pageReference == title
    assert response.result.instruction == expected


def test_ambiguous_source_cannot_borrow_model_edit_instruction():
    provider = FakeLLMProvider([json.dumps(result(instruction="Add a TEXT block"))])
    response = asyncio.run(PageIntentService(provider).process(PageIntentRequest(instruction="Page Release 2.0?")))
    assert response.result.intent == "UNCLEAR"
    assert response.result.instruction is None

UNCLEAR = result(intent="UNCLEAR", reference_type="UNRESOLVED", page_reference=None,
                 instruction=None, needs_clarification=True)


# Kế hoạch tích to-do: qwen3:1.7b answered UNCLEAR for these on the real Ask AI page.
@pytest.mark.parametrize("source,instruction", [
    ("tích gửi email trong trang sub man", "tích gửi email"),
    ("tich gui email trong trang sub man", "tich gui email"),
    ("đánh dấu đã hoàn thành phần gửi email ở trang sub man", "đánh dấu đã hoàn thành phần gửi email"),
    ("hoàn thành gửi email trong trang sub man", "hoàn thành gửi email"),
    ("gửi email xong rồi, trong trang sub man", "gửi email xong rồi,"),
    ("bỏ tích in tài liệu trong trang sub man", "bỏ tích in tài liệu"),
])
def test_grounds_todo_ticks_the_model_left_unclear(source, instruction):
    provider = FakeLLMProvider([json.dumps(UNCLEAR, ensure_ascii=False)])
    actual = asyncio.run(PageIntentService(provider).process(PageIntentRequest(instruction=source)))
    assert actual.result.model_dump() == result(page_reference="sub man", instruction=instruction)


def test_tick_on_the_open_page_is_grounded_to_it():
    provider = FakeLLMProvider([json.dumps(UNCLEAR, ensure_ascii=False)])
    actual = asyncio.run(PageIntentService(provider).process(
        PageIntentRequest(instruction="tích gửi email", currentPageId="page-1")))
    assert actual.result.model_dump() == result(
        reference_type="CURRENT_PAGE", page_reference=None, instruction="tích gửi email")


# Kế hoạch sửa chữ block: unaccented and "thay … bằng …" edits are grounded too.
@pytest.mark.parametrize("source,instruction", [
    ("đổi heading Việc tuần sau thành Việc tháng sau trong trang sub man",
     "đổi heading Việc tuần sau thành Việc tháng sau"),
    ("doi tuan sau thanh thang sau trong trang sub man", "doi tuan sau thanh thang sau"),
    ("thay in tài liệu bằng in tài liệu họp trong trang sub man", "thay in tài liệu bằng in tài liệu họp"),
])
def test_grounds_block_text_edits_the_model_left_unclear(source, instruction):
    provider = FakeLLMProvider([json.dumps(UNCLEAR, ensure_ascii=False)])
    actual = asyncio.run(PageIntentService(provider).process(PageIntentRequest(instruction=source)))
    assert actual.result.model_dump() == result(page_reference="sub man", instruction=instruction)



@pytest.mark.parametrize(("source", "instruction"), [
    ("them to-do on chuong 4 vao phan mon toan o trang Thử L5", "them to-do on chuong 4 vao phan mon toan"),
    ("them to-do on chuong 4 vao phan mon toan ở trang Thử L5", "them to-do on chuong 4 vao phan mon toan"),
    ("them doan van hop luc 9h vao trang Thử L5", "them doan van hop luc 9h"),
    ("sua on chuong 1 thanh on chuong 9 o trang Thử L5", "sua on chuong 1 thanh on chuong 9"),
    ("xoa on chuong 1 tren trang Thử L5", "xoa on chuong 1"),
])
def test_grounds_unaccented_edits_the_model_left_unclear(source, instruction):
    provider = FakeLLMProvider([json.dumps(UNCLEAR, ensure_ascii=False)])
    actual = asyncio.run(PageIntentService(provider).process(PageIntentRequest(instruction=source)))
    assert actual.result.model_dump() == result(page_reference="Thử L5", instruction=instruction)


def test_grounds_an_unaccented_edit_of_the_open_page():
    provider = FakeLLMProvider([json.dumps(UNCLEAR, ensure_ascii=False)])
    actual = asyncio.run(PageIntentService(provider).process(
        PageIntentRequest(instruction="them to-do on chuong 4 vao phan mon toan", currentPageId="page-1")))
    assert actual.result.intent == "MODIFY_PAGE"
    assert actual.result.referenceType == "CURRENT_PAGE"


@pytest.mark.parametrize("source", ["xem trang Thử L5", "mo trang Thử L5", "tao trang Thử L5"])
def test_unaccented_requests_without_an_edit_are_not_edits(source):
    provider = FakeLLMProvider([json.dumps(UNCLEAR, ensure_ascii=False)] * 2)
    actual = asyncio.run(PageIntentService(provider).process(PageIntentRequest(instruction=source)))
    assert actual.result.intent != "MODIFY_PAGE"


@pytest.mark.parametrize("text", [
    "thêm 1 heading có tên là Hôm nay ăn gì",
    "tạo giúp tôi thêm 1 database có tên là love you đi",
])
def test_a_block_without_a_page_asks_which_page_without_the_model(text):
    provider = FakeLLMProvider([json.dumps(result(intent="OTHER", reference_type="UNRESOLVED", page_reference=None))])
    response = asyncio.run(PageIntentService(provider).process(PageIntentRequest(instruction=text)))
    assert (response.result.intent, response.result.referenceType, response.result.needsClarification) == (
        "MODIFY_PAGE", "UNRESOLVED", True)
    assert response.provider == "deterministic" and provider.calls == []


def test_a_block_with_an_open_page_still_edits_that_page():
    provider = FakeLLMProvider([json.dumps(result(reference_type="CURRENT_PAGE", page_reference=None,
                                                  instruction="thêm 1 heading có tên là Hôm nay ăn gì"))])
    request = PageIntentRequest(instruction="thêm 1 heading có tên là Hôm nay ăn gì", currentPageId="page-1")
    response = asyncio.run(PageIntentService(provider).process(request))
    assert response.result.referenceType == "CURRENT_PAGE"
