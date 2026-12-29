import pytest

from app.shared.truncated_answer import complete_part


@pytest.mark.parametrize(("text", "kept"), [
    ("Câu một. Câu hai. Câu ba đang", "Câu một. Câu hai."),
    ("Các bước:\n1. Cài Docker\n2. Chạy", "Các bước:\n1. Cài Docker"),
    ("Mở đầu. Các bước: 1. Cài", "Mở đầu."),
    ("Ra mắt năm 2013. Sau đó", "Ra mắt năm 2013."),
    ("Tổng số việc là 12. Sau đó", "Tổng số việc là 12."),
    ("1. Cài Docker. 2. Chạy", "1. Cài Docker."),
    ("Phiên bản 3.5 đang", ""),
    ("Đang viết dở", ""),
    ("Câu một. Câu hai.", "Câu một. Câu hai."),
])
def test_only_complete_sentences_or_lines_are_kept(text: str, kept: str) -> None:
    assert complete_part(text) == kept
