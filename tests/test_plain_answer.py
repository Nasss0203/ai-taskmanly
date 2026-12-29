import pytest

from app.shared.plain_answer import plain_answer


@pytest.mark.parametrize(('text', 'plain'), [
    ('**EC2** là máy ảo, **Lambda (serverless)**: chạy hàm.', 'EC2 là máy ảo, Lambda (serverless): chạy hàm.'),
    ('## Kết luận\n- **Một**\n- Hai', 'Kết luận\n- Một\n- Hai'),
    ('2**3 bằng 8, C# và #tag', '2**3 bằng 8, C# và #tag'),
    ('Dùng `f(**kwargs)`:\n```\n# ghi chú\nf(**a)\n```', 'Dùng `f(**kwargs)`:\n```\n# ghi chú\nf(**a)\n```'),
])
def test_only_bold_and_heading_marks_are_removed(text: str, plain: str) -> None:
    assert plain_answer(text) == plain
