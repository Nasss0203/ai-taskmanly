import hashlib

import pytest

from app.modules.writing.prompts import build_writing_prompt
from app.modules.writing.schemas import WritingAction

SOURCE = "Con mèo nhà mình rất thích nằm phơi nắng ở cửa sổ."
LENGTH_RULE = (
    "- Kết quả phải dài hơn rõ rệt, khoảng gấp rưỡi văn bản nguồn và không quá ba lần văn bản nguồn, "
    "một đến hai câu; chỉ nói rõ hơn các ý đã có, không thêm dữ kiện, ví dụ, nguyên nhân hay kết quả mới."
)
REMOVED = [
    "Nếu không thể viết dài hơn mà không thêm thông tin mới, hãy giữ nguyên văn bản nguồn hoặc chỉ paraphrase rất nhẹ.",
    "Không bắt buộc kết quả phải dài hơn văn bản nguồn.",
]
KEPT = [
    "Mọi khẳng định trong kết quả phải có ý tương ứng trực tiếp trong văn bản nguồn.",
    "Không sử dụng kiến thức bên ngoài.",
]


def test_expand_prompt_asks_for_a_clearly_longer_text() -> None:
    system, user = build_writing_prompt(WritingAction.EXPAND, SOURCE)
    assert f"QUY TẮC BẮT BUỘC:\n{LENGTH_RULE}\n" in system
    for line in REMOVED:
        assert line not in system
    for line in KEPT:
        assert line in system
    assert user == SOURCE


@pytest.mark.parametrize(("action", "digest"), [
    (WritingAction.SHORTEN, "d8febec016f1c489ff599acc304da5243940ea7ef4083592ba39ca3faab4af25"),
    (WritingAction.CONTINUE, "c5d9653f218f8d389b3e32639e3974e0ade9e311667e8fecebf039c368c2d7ea"),
])
def test_other_system_prompts_are_unchanged(action: WritingAction, digest: str) -> None:
    system, _ = build_writing_prompt(action, SOURCE)
    assert hashlib.sha256(system.encode("utf-8")).hexdigest() == digest
