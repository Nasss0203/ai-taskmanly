import asyncio
import copy
import json

import pytest

from app.modules.modification_planner.schemas.modification_planner_schema import ModificationPlannerRequest
from app.modules.modification_planner.services.modification_planner_service import ModificationPlannerService
from scripts.evaluate_generation import CONTEXTS
from tests.fakes.fake_async_llm_provider import FakeLLMProvider


def block(index: int, kind: str, text: str, checked: bool | None = None) -> dict:
    content = {"text": text} if checked is None else {"text": text, "checked": checked}
    return {"id": f"d{index}", "parentBlockId": None, "type": kind, "orderIndex": index, "title": None,
            "content": content, "styleConfig": {"level": 2} if kind == "HEADER" else None, "dataConfig": None}


def page(blocks: list[dict]) -> dict:
    context = copy.deepcopy(CONTEXTS["trip"])
    context["page"]["title"] = "Dã ngoại cuối tuần"
    context["blocks"] = blocks
    context["completeness"]["blocks"] = {"total": len(blocks), "included": len(blocks), "truncated": False}
    return context


PICNIC = page([
    block(0, "HEADER", "Việc cần làm"),
    block(1, "TODO", "Đặt xe", True), block(2, "TODO", "Mua đồ ăn", False), block(3, "TODO", "Mang lều", False),
    block(4, "TODO", "Kiểm tra thời tiết", True), block(5, "TODO", "Gom tiền quỹ", False),
    block(6, "TEXT", "Nhóm 8 người đi Cần Giờ thứ Bảy này. Hẹn 7 giờ sáng ở cổng trường."),
])

NO_HEADER = page([
    block(0, "TODO", "Đặt xe", False), block(1, "TODO", "Mua đồ ăn", False),
    block(2, "TEXT", "Ghi chú: đi sớm."),
])


def by_rule(instruction: str, context: dict):
    provider = FakeLLMProvider([])
    request = ModificationPlannerRequest.model_validate({"instruction": instruction, "context": context})
    response = asyncio.run(ModificationPlannerService(provider).process(request))
    assert provider.calls == []
    return response.result


def by_model(instruction: str, context: dict, after: str | None, blocks: list[dict]):
    batch = {"operations": [{"type": "INSERT_BLOCKS", "parentBlockId": None, "afterBlockId": after, "blocks": blocks}]}
    route = {"status": "PLAN_READY", "operationTypes": ["INSERT_BLOCKS"]}
    provider = FakeLLMProvider([json.dumps(route), json.dumps(batch, ensure_ascii=False)])
    request = ModificationPlannerRequest.model_validate({"instruction": instruction, "context": context})
    return asyncio.run(ModificationPlannerService(provider).process(request)).result


def place(plan) -> tuple[str | None, str | None]:
    return plan.operations[0].parentBlockId, plan.operations[0].afterBlockId


@pytest.mark.parametrize("instruction", [
    "thêm việc chuẩn bị loa vào trang Dã ngoại cuối tuần",
    "trang Dã ngoại cuối tuần ghi thêm việc chuẩn bị loa giúp mình",
    "thêm to-do Chuẩn bị loa vào trang Dã ngoại cuối tuần",
])
def test_a_new_todo_joins_the_todos_of_the_last_section(instruction: str) -> None:
    plan = by_rule(instruction, PICNIC)
    assert [(b.type, b.content.text) for b in plan.operations[0].blocks] == [("TODO", "Chuẩn bị loa")]
    assert place(plan) == (None, "d5")


def test_the_model_path_uses_the_same_place() -> None:
    plan = by_model("nhóm cần thêm một việc nữa là mượn bếp ga, ghi vào trang Dã ngoại cuối tuần", PICNIC, "d1",
                    [{"type": "TODO", "content": {"text": "Mượn bếp ga", "checked": False}}])
    assert place(plan) == (None, "d5")


def test_a_page_without_headings_uses_its_last_todo() -> None:
    assert place(by_rule("thêm việc Mang nước vào trang Dã ngoại cuối tuần", NO_HEADER)) == (None, "d1")


def test_a_last_section_without_todos_still_goes_to_the_end() -> None:
    context = page([*PICNIC["blocks"][:6], block(6, "HEADER", "Ghi chú"), block(7, "TEXT", "Đi sớm.")])
    assert place(by_rule("thêm việc chuẩn bị loa vào trang Dã ngoại cuối tuần", context)) == (None, "d7")


def test_a_heading_or_a_paragraph_still_goes_to_the_end() -> None:
    assert place(by_rule("thêm heading Chi phí vào trang Dã ngoại cuối tuần", PICNIC)) == (None, "d6")
    plan = by_model("thêm đoạn văn nhắc mọi người mang áo mưa vào trang Dã ngoại cuối tuần", PICNIC, "d2",
                    [{"type": "TEXT", "content": {"text": "Nhớ mang áo mưa."}}])
    assert place(plan) == (None, "d6")


def test_mixed_new_blocks_still_go_to_the_end() -> None:
    plan = by_model("thêm phần chi phí vào trang Dã ngoại cuối tuần", PICNIC, "d2",
                    [{"type": "HEADER", "content": {"text": "Chi phí"}, "styleConfig": {"level": 2}},
                     {"type": "TODO", "content": {"text": "Chia tiền xe", "checked": False}}])
    assert place(plan) == (None, "d6")


def test_a_named_place_keeps_the_model_position() -> None:
    plan = by_model("thêm to-do Chuẩn bị loa ở cuối trang Dã ngoại cuối tuần", PICNIC, "d6",
                    [{"type": "TODO", "content": {"text": "Chuẩn bị loa", "checked": False}}])
    assert place(plan) == (None, "d6")


def test_a_last_todo_that_ends_the_page_is_unchanged() -> None:
    context = page(PICNIC["blocks"][:6])
    assert place(by_rule("thêm việc chuẩn bị loa vào trang Dã ngoại cuối tuần", context)) == (None, "d5")
