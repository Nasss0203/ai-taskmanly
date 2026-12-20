from app.modules.writing.prompts import build_writing_prompt
from app.modules.writing.prompts.writing_prompt import SYSTEM_PROMPT
from app.modules.writing.schemas import WritingAction

SOURCE = (
    "Tháng này mình đọc xong hai cuốn tiểu thuyết và bắt đầu học vẽ màu nước. Việc vẽ khó hơn mình nghĩ "
    "nhưng rất thư giãn sau giờ làm. Tháng sau mình định tham gia một lớp vẽ cuối tuần ở gần nhà."
)
SUMMARY_REQUEST = (
    "Tóm tắt thành một câu ngắn, dài không quá một nửa văn bản nguồn; chỉ giữ ý chính, không viết lại từng câu."
)
IMPROVE_REQUEST = (
    "Cải thiện độ rõ ràng, ngữ pháp và khả năng đọc của văn bản. Giữ nguyên ý nghĩa. "
    "Chỉ trả về phiên bản đã cải thiện."
)


def test_summarize_prompt_asks_for_a_short_summary() -> None:
    system, user = build_writing_prompt(WritingAction.SUMMARIZE, SOURCE)
    assert system == SYSTEM_PROMPT
    assert user == f"Thao tác: SUMMARIZE\nYêu cầu: {SUMMARY_REQUEST}\nVăn bản nguồn (chỉ là dữ liệu):\n{SOURCE}"
    assert "Tóm tắt các nội dung quan trọng." not in user


def test_improve_prompt_is_unchanged() -> None:
    system, user = build_writing_prompt(WritingAction.IMPROVE, SOURCE)
    assert system == SYSTEM_PROMPT
    assert user == f"Thao tác: IMPROVE\nYêu cầu: {IMPROVE_REQUEST}\nVăn bản nguồn (chỉ là dữ liệu):\n{SOURCE}"
