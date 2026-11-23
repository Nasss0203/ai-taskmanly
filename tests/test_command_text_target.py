import asyncio

import pytest

from app.modules.modification_planner.schemas.modification_planner_schema import ModificationPlannerRequest
from app.modules.modification_planner.services.explicit_content import parse_explicit_blocks
from app.modules.modification_planner.services.modification_planner_service import ModificationPlannerService
from app.modules.modification_planner.services.sentence_text import command_text
from scripts.check_agreement import contexts
from tests.fakes.fake_async_llm_provider import FakeLLMProvider


@pytest.mark.parametrize(("instruction", "command"), [
    ("thêm task Tối ưu tốc độ tải trang vào bảng Tasks", "thêm task Tối ưu tốc độ tải trang vào bảng Tasks"),
    ("thêm việc Tải trang mẫu về máy", "thêm việc Tải trang mẫu về máy"),
    ("thêm việc A tại trang Hội họp tuần", "thêm việc A"),
    ("thêm việc A tai trang Hoi hop tuan", "thêm việc A"),
    ("thêm việc A vào trang Hội họp tuần", "thêm việc A"),
    ("thêm việc tải trang mẫu tại trang Hội họp tuần", "thêm việc tải trang mẫu"),
])
def test_command_text_keeps_tai_trang_as_content(instruction: str, command: str) -> None:
    assert command_text(instruction) == command


def test_row_named_with_tai_trang_is_drafted_by_rule() -> None:
    provider = FakeLLMProvider([])
    request = ModificationPlannerRequest(
        instruction="thêm task Tối ưu tốc độ tải trang vào bảng Tasks", context=contexts("dev")["release"],
    )
    plan = asyncio.run(ModificationPlannerService(provider).process(request)).result
    assert provider.calls == []
    operation = plan.operations[0]
    assert operation.type == "CREATE_DATABASE_ROWS"
    assert [list(row.values.values()) for row in operation.rows] == [["Tối ưu tốc độ tải trang"]]


def test_explicit_todo_keeps_tai_trang() -> None:
    assert parse_explicit_blocks("thêm to-do tải trang mẫu về máy") == [("TODO", "Tải trang mẫu về máy")]
    assert parse_explicit_blocks("thêm to-do A tại trang Hội họp tuần") == [("TODO", "A")]
