import asyncio
import copy

import pytest
from pydantic import ValidationError

from app.modules.modification_planner.schemas.modification_planner_schema import (
    AiPageContext,
    CreateDatabaseOperation,
    ModificationPlannerRequest,
)
from app.modules.modification_planner.services.database_create import plan_database_create
from app.modules.modification_planner.services.modification_planner_service import ModificationPlannerService
from scripts.evaluate_generation import CONTEXTS
from tests.fakes.fake_async_llm_provider import FakeLLMProvider


def context(page: str = "release") -> AiPageContext:
    return AiPageContext.model_validate(CONTEXTS[page])


def created(instruction: str, page: str = "release"):
    plan = plan_database_create(instruction, context(page))
    return None if plan is None else plan.operations[0]


def columns(operation) -> list[tuple[str, str, list[str]]]:
    return [(prop.name, prop.type, prop.options) for prop in operation.properties]


@pytest.mark.parametrize("instruction", [
    "thêm database có tên là LV",
    "thêm 1 database tên LV",
    "thêm bảng LV",
    "them bang LV",
    'thêm bảng "LV"',
    "add a database named LV",
])
def test_a_named_table_gets_one_title_column(instruction) -> None:
    operation = created(instruction)
    assert operation.type == "CREATE_DATABASE"
    assert operation.name == "LV"
    assert columns(operation) == [("Tên", "TITLE", [])]


def test_tao_them_is_read_through_the_planner() -> None:
    service = ModificationPlannerService(FakeLLMProvider([]))
    request = ModificationPlannerRequest(instruction="tạo thêm 1 database có tên là LV đi", context=CONTEXTS["release"])
    response = asyncio.run(service.process(request))
    assert response.model == "database-create-v1"
    assert response.result.operations[0].name == "LV"


def test_a_quoted_name_may_hold_any_word() -> None:
    assert created('thêm bảng "Việc với khách"').name == "Việc với khách"


def test_listed_columns_keep_their_words_order_and_types() -> None:
    operation = created("thêm bảng Chi tiêu với các cột Tên, Số tiền, Ngày, Trạng thái (Chờ, Xong), Ghi chú")
    assert operation.name == "Chi tiêu"
    assert columns(operation) == [
        ("Tên", "TITLE", []), ("Số tiền", "NUMBER", []), ("Ngày", "DATE", []),
        ("Trạng thái", "SELECT", ["Chờ", "Xong"]), ("Ghi chú", "TEXT", []),
    ]


def test_the_table_goes_after_the_last_root_block() -> None:
    operation = created("thêm bảng LV")
    roots = sorted((b for b in context().blocks if b.parentBlockId is None), key=lambda b: b.orderIndex)
    assert (operation.parentBlockId, operation.afterBlockId) == (None, roots[-1].id)


def test_an_empty_page_gets_the_table_first() -> None:
    data = copy.deepcopy(CONTEXTS["release"])
    data["blocks"] = []
    operation = plan_database_create("thêm bảng LV", AiPageContext.model_validate(data)).operations[0]
    assert (operation.parentBlockId, operation.afterBlockId) == (None, None)


def test_a_table_without_a_name_asks_for_one() -> None:
    plan = plan_database_create("thêm 1 database", context())
    assert plan.status == "NEED_MORE_CONTEXT"
    assert plan.contextRequests[0].question.startswith("Bảng mới tên là gì?")


@pytest.mark.parametrize("instruction", [
    "thêm dòng Gọi khách vào bảng Tasks",
    "thêm task Viết test API vào bảng Tasks",
    "thêm database LV và thêm to-do A",
    "thêm heading Bảng giá",
    "thêm bảng Chi tiêu với các cột Tên, Tên",
    "thêm bảng chi phí gồm 3 dòng",
    "thêm bảng Chi tiêu với 3 dòng",
    "thêm database Chi tiêu vào bảng Tasks",
])
def test_other_sentences_are_not_a_new_table(instruction) -> None:
    assert created(instruction) is None


def test_a_place_the_page_lacks_is_left_to_the_missing_target_rule() -> None:
    assert created("thêm bảng Sách vào phần Không có") is None


@pytest.mark.parametrize("properties", [
    [{"name": "Tên", "type": "TEXT"}],
    [{"name": "Tên", "type": "TITLE"}, {"name": "Khác", "type": "TITLE"}],
    [{"name": "Ngày", "type": "DATE"}, {"name": "Tên", "type": "TITLE"}],
    [{"name": "Tên", "type": "TITLE"}, {"name": "Số", "type": "NUMBER", "options": ["A"]}],
    [{"name": "Tên", "type": "TITLE"}, {"name": "Url", "type": "URL"}],
])
def test_the_schema_refuses_a_table_without_one_title_first(properties) -> None:
    with pytest.raises(ValidationError):
        CreateDatabaseOperation.model_validate({
            "type": "CREATE_DATABASE", "parentBlockId": None, "afterBlockId": None,
            "name": "LV", "properties": properties,
        })


def test_the_schema_refuses_a_name_longer_than_the_column() -> None:
    with pytest.raises(ValidationError):
        CreateDatabaseOperation.model_validate({
            "type": "CREATE_DATABASE", "parentBlockId": None, "afterBlockId": None,
            "name": "x" * 256, "properties": [{"name": "Tên", "type": "TITLE"}],
        })
