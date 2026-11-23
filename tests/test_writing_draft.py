import asyncio

import pytest
from pydantic import ValidationError

from app.core.exceptions import WritingNotDoneError
from app.modules.intent.schemas.intent_schema import IntentExtraction, IntentRequest
from app.modules.intent.services.intent_service import IntentService
from app.modules.writing.prompts import build_writing_prompt
from app.modules.writing.schemas import WritingAction, WritingRequest
from app.modules.writing.services import WritingService
from app.modules.writing.services.writing_check import writing_problem
from tests.fakes.fake_async_llm_provider import FakeLLMProvider


class NoModel:
    provider_name = "none"
    model_name = "none"

    async def generate(self, *args, **kwargs):
        raise AssertionError("the rules must answer")


class ModelSays:
    provider_name = "fake"
    model_name = "fake"

    def __init__(self, text: str) -> None:
        self.text = text

    async def generate(self, *args, **kwargs):
        from app.llm.base import LLMGenerationResult

        return LLMGenerationResult(text=self.text)


def intent(sentence: str, selected: str | None = None, provider=None):
    request = IntentRequest(instruction=sentence, selectedText=selected)
    return asyncio.run(IntentService(provider or NoModel()).process(request)).result


@pytest.mark.parametrize("sentence", [
    "viết một đoạn ngắn mời mọi người đi đá bóng sáng chủ nhật",
    "viết email xin nghỉ phép 2 ngày",
    "Viết một đoạn giới thiệu Taskmanly",
    "soạn thông báo họp tuần sau vào 9 giờ sáng thứ hai",
    "viết lời chúc sinh nhật cho chị Lan",
    "soạn tin nhắn nhắc cả nhóm nộp báo cáo trước thứ sáu",
    "viết giúp mình lời cảm ơn khách hàng đã ủng hộ cửa hàng",
    "bạn viết cho tôi một bức thư xin lỗi khách vì giao hàng trễ",
    "viết bài đăng facebook quảng cáo quán cà phê mới mở",
    "nhờ bạn soạn đoạn giới thiệu bản thân để đi phỏng vấn",
    "mình muốn viết email cảm ơn đối tác sau buổi gặp",
    "viết thư mời phụ huynh họp lớp cuối năm",
])
def test_a_request_for_new_short_text_is_a_draft(sentence: str) -> None:
    result = intent(sentence)
    assert (result.intent, result.writingAction, result.language) == ("WRITING", "DRAFT", None)


def test_a_draft_in_a_named_language_carries_it() -> None:
    result = intent("viết một đoạn ngắn bằng tiếng Anh chào mừng thành viên mới")
    assert (result.intent, result.writingAction, result.language) == ("WRITING", "DRAFT", "English")


@pytest.mark.parametrize("sentence, selected, expected", [
    ("soạn kế hoạch họp tuần", None, ("CREATE_PAGE", None)),
    ("Soạn tài liệu hướng dẫn dùng Git cho team", None, ("CREATE_PAGE", None)),
    ("viết vào trang Thử AI một đoạn ngắn mời mọi người đi đá bóng", None, ("MODIFY_PAGE", None)),
    ("ở trang Họp nhóm viết thêm một đoạn tóm tắt buổi họp", None, ("MODIFY_PAGE", None)),
    ("viết lại cho lịch sự hơn câu mai tụi mày ra sân sớm nha đừng để tao chờ", None, ("WRITING", "IMPROVE")),
    ("viết lại cho hay hơn", "Cả nhóm họp xong sớm hôm nay.", ("WRITING", "IMPROVE")),
    ("Viết lại cho hay hơn", None, ("UNCLEAR", None)),
    ("viết đi", None, ("UNCLEAR", None)),
    ("viết email", None, ("UNCLEAR", None)),
    ("viết tiếp đoạn này", "Cả nhóm họp xong sớm hôm nay.", ("WRITING", "CONTINUE")),
])
def test_near_requests_keep_their_meaning(sentence, selected, expected) -> None:
    result = intent(sentence, selected)
    assert (result.intent, result.writingAction) == expected


def test_a_model_draft_without_rule_evidence_is_unclear() -> None:
    answer = '{"intent":"WRITING","writingAction":"DRAFT","language":null}'
    assert intent("nghĩ giúp mình vài ý cho buổi họp", provider=ModelSays(answer)).intent == "UNCLEAR"


def test_draft_may_carry_a_language_but_other_rewrites_may_not() -> None:
    IntentExtraction.model_validate({"intent": "WRITING", "writingAction": "DRAFT", "language": "English"})
    with pytest.raises(ValidationError):
        IntentExtraction.model_validate({"intent": "WRITING", "writingAction": "IMPROVE", "language": "English"})


REQUEST = "viết một đoạn ngắn mời mọi người đi đá bóng sáng chủ nhật"
GOOD = "Sáng chủ nhật này cả nhóm cùng ra sân đá bóng nhé! Mọi người nhớ đến đúng giờ và mang giày."


@pytest.mark.parametrize("result, problem", [
    (GOOD, None),
    (" ".join(["chữ"] * 151), "draft_too_long"),
    ("Đây là đoạn văn bạn cần: " + GOOD, "lead_in"),
    ("Dưới đây là lời mời:\n" + GOOD, "lead_in"),
    (REQUEST, "copied_request"),
    ("This Sunday morning let's all play football together. Please come on time.", "language_changed"),
])
def test_draft_checks(result: str, problem: str | None) -> None:
    assert writing_problem(WritingAction.DRAFT, REQUEST, result, None) == problem


def test_a_draft_in_english_must_be_english() -> None:
    request = "viết một đoạn ngắn bằng tiếng Anh chào mừng thành viên mới"
    assert writing_problem(WritingAction.DRAFT, request, "Chào mừng bạn đến với nhóm!", "English") == "draft_wrong_language"
    assert writing_problem(WritingAction.DRAFT, request, "Welcome to the team!", "English") is None


def test_draft_prompt_names_the_request_and_language() -> None:
    system, user = build_writing_prompt(WritingAction.DRAFT, REQUEST, None)
    assert REQUEST in user
    assert "150" in system
    system, _ = build_writing_prompt(WritingAction.DRAFT, REQUEST, "English")
    assert "English" in system


def test_a_draft_failing_twice_is_not_done() -> None:
    provider = FakeLLMProvider([" ".join(["chữ"] * 200)] * 2)
    service = WritingService(llm_provider=provider)
    with pytest.raises(WritingNotDoneError):
        asyncio.run(service.process(WritingRequest(action=WritingAction.DRAFT, text=REQUEST)))
    assert len(provider.calls) == 2


def test_a_good_draft_is_returned() -> None:
    provider = FakeLLMProvider([GOOD])
    response = asyncio.run(WritingService(llm_provider=provider).process(
        WritingRequest(action=WritingAction.DRAFT, text=REQUEST)))
    assert response.result == GOOD


MEETING = "soạn thông báo họp lúc 9 giờ sáng thứ hai"


@pytest.mark.parametrize("request_text, result, problem", [
    (REQUEST, "Chủ nhật này ngày 10/4 cả nhóm ra sân đá bóng nhé!", "invented_detail"),
    (REQUEST, "Sáng chủ nhật cả nhóm ra sân lúc 7h30 nhé!", "invented_detail"),
    (REQUEST, "Sáng chủ nhật này mình cùng ra sân [Địa điểm] lúc [Giờ] nhé!", None),
    ("viết email xin nghỉ phép 2 ngày", "Kính gửi anh, em xin phép nghỉ 2 ngày vì việc gia đình.", None),
    ("viết email xin nghỉ phép hai ngày", "Kính gửi anh, em xin phép nghỉ 2 ngày vì việc gia đình.", None),
    (MEETING, "Mời cả nhóm họp lúc 9 giờ sáng thứ Hai tại phòng họp.", None),
    (MEETING, "Mời cả nhóm họp lúc 9 giờ sáng thứ Ba tại phòng họp.", "invented_detail"),
    ("viết lời xin lỗi vì đến họp muộn", "Mình xin lỗi vì đến họp muộn hôm thứ Bảy.", "invented_detail"),
    (REQUEST, "Sáng chủ nhật mọi người ra sân lúc bảy giờ sáng nhé!", "invented_detail"),
    (REQUEST, "Sáng chủ nhật mọi người có mặt ở sân trước mười giờ nhé!", "invented_detail"),
    (MEETING, "Mời cả nhóm họp lúc chín giờ sáng thứ Hai.", None),
    ("viết lời xin lỗi vì đến họp muộn", "Mình thành thật xin lỗi, đây là lần thứ hai mình đến muộn.", None),
    ("nhờ bạn soạn đoạn giới thiệu bản thân để đi phỏng vấn", "Em là sinh viên năm thứ ba ngành [Ngành].", None),
])
def test_a_draft_must_not_invent_dates_times_or_numbers(request_text, result, problem) -> None:
    assert writing_problem(WritingAction.DRAFT, request_text, result, None) == problem


def test_an_english_draft_must_not_invent_a_weekday() -> None:
    request = "viết một đoạn ngắn bằng tiếng Anh chào mừng thành viên mới"
    assert writing_problem(WritingAction.DRAFT, request, "Welcome to the team! See you on Saturday.", "English") \
        == "invented_detail"
    assert writing_problem(WritingAction.DRAFT, request, "Welcome to the team!", "English") is None


def test_a_draft_inventing_details_twice_is_not_done() -> None:
    provider = FakeLLMProvider(["Chủ nhật ngày 10/4 ra sân lúc 7h30 nhé!"] * 2)
    with pytest.raises(WritingNotDoneError):
        asyncio.run(WritingService(llm_provider=provider).process(
            WritingRequest(action=WritingAction.DRAFT, text=REQUEST)))
    assert len(provider.calls) == 2


def test_draft_prompt_asks_for_blanks_instead_of_invented_details() -> None:
    system, _ = build_writing_prompt(WritingAction.DRAFT, REQUEST, None)
    assert "[Ngày]" in system and "[Giờ]" in system and "[Địa điểm]" in system
