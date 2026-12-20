import asyncio

import pytest

from app.modules.modification_planner.schemas.modification_planner_schema import ModificationPlannerRequest
from app.modules.modification_planner.services.explicit_content import mentions_position, parse_explicit_blocks
from app.modules.modification_planner.services.modification_planner_service import ModificationPlannerService
from scripts.check_agreement import contexts
from tests.fakes.fake_async_llm_provider import FakeLLMProvider

VM022 = "ghi thêm một đoạn khách hàng muốn xem bản demo vào đầu tháng sau vào cuối trang"


@pytest.mark.parametrize(("instruction", "blocks"), [
    (VM022, [("TEXT", "Khách hàng muốn xem bản demo vào đầu tháng sau")]),
    ("thêm đoạn họp vào cuối tuần sau", [("TEXT", "Họp vào cuối tuần sau")]),
    ("thêm to-do nộp thuế vào cuối quý", [("TODO", "Nộp thuế vào cuối quý")]),
    ("thêm đoạn A vào đầu trang", [("TEXT", "A")]),
])
def test_time_after_dau_cuoi_is_content(instruction: str, blocks: list[tuple[str, str]]) -> None:
    assert parse_explicit_blocks(instruction) == blocks


def test_time_phrase_is_not_a_place() -> None:
    assert mentions_position("thêm đoạn họp vào cuối tuần sau") is False
    assert mentions_position("thêm đoạn A vào đầu trang") is True


def test_vm022_is_drafted_by_rule_at_the_page_end() -> None:
    provider = FakeLLMProvider([])
    context = contexts("dev")["meeting"]
    request = ModificationPlannerRequest(instruction=VM022, context=context)
    plan = asyncio.run(ModificationPlannerService(provider).process(request)).result
    assert provider.calls == []
    operation = plan.operations[0]
    assert operation.type == "INSERT_BLOCKS"
    assert [(block.type, block.content.text) for block in operation.blocks] == [
        ("TEXT", "Khách hàng muốn xem bản demo vào đầu tháng sau"),
    ]
    roots = [block["id"] for block in context["blocks"] if not block.get("parentBlockId")]
    assert (operation.parentBlockId, operation.afterBlockId) == (None, roots[-1])
