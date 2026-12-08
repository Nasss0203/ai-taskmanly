import asyncio
import copy
import json

import pytest

from app.modules.modification_planner.schemas.modification_planner_schema import (
    AiPageContext,
    ModificationPlannerRequest,
)
from app.modules.modification_planner.services.database_rows import plan_database_rows
from app.modules.modification_planner.services.modification_planner_service import ModificationPlannerService
from app.modules.modification_planner.services.todo_status import PLAN_ADAPTER
from app.modules.modification_planner.services.unnamed_rows import keep_general_rows, unnamed_rows
from scripts.evaluate_generation import CONTEXTS
from tests.fakes.fake_async_llm_provider import FakeLLMProvider


def release() -> AiPageContext:
    return AiPageContext.model_validate(CONTEXTS["release"])


def empty_release(title: str = "Release 2.0", table: str = "Tasks") -> AiPageContext:
    data = copy.deepcopy(CONTEXTS["release"])
    data["page"]["title"] = title
    data["databases"][0].update(name=table, rows=[])
    data["completeness"]["rows"][0].update(total=0, included=0)
    return AiPageContext.model_validate(data)


def drafted(names: list[str], status: str | None = "o-todo"):
    return PLAN_ADAPTER.validate_python({
        "schemaVersion": 1, "type": "AI_MODIFICATION_PLAN", "pageId": "page-1",
        "status": "PLAN_READY", "summary": "thêm dòng vào bảng Tasks",
        "operations": [{"type": "CREATE_DATABASE_ROWS", "databaseId": "db-tasks",
                        "rows": [{"values": {"p-name": name, "p-status": status}} for name in names]}],
    })


@pytest.mark.parametrize(("instruction", "count"), [
    ("thêm dòng vào bảng Tasks", 3),
    ('thêm dòng vào bảng "Tasks"', 3),
    ("thêm 2 dòng vào bảng Tasks", 2),
    ("Thêm ba dòng vào bảng Tasks", 3),
    ("thêm 8 dòng vào bảng Tasks", 5),
    ("tạo thêm dữ liệu cho bảng Tasks", 3),
    ("thêm 1 dòng mới vào bảng Tasks", 1),
    ('thêm dòng vào bảng "Tasks" ở trang "Release"', 3),
])
def test_rows_without_names_are_found(instruction, count) -> None:
    found = unnamed_rows(instruction, release())
    assert found is not None
    assert (found[0].id, found[1]) == ("db-tasks", count)


@pytest.mark.parametrize("instruction", [
    "thêm task Viết test API vào bảng Tasks",
    "thêm 2 dòng vào bảng Tasks: A, B",
    "thêm dòng vào bảng Chi tiêu",
    "thêm dòng 'Sửa lỗi' vào bảng Tasks",
])
def test_named_rows_or_other_tables_are_not_unnamed(instruction) -> None:
    assert unnamed_rows(instruction, release()) is None


@pytest.mark.parametrize("instruction", [
    "thêm dòng vào bảng Tasks",
    "thêm 3 dòng vào bảng Tasks",
    "thêm dữ liệu mẫu vào bảng Tasks",
])
def test_the_row_rule_never_names_a_row_after_the_row_word(instruction) -> None:
    assert plan_database_rows(instruction, release()) is None


def test_a_quoted_row_word_is_still_a_name() -> None:
    plan = plan_database_rows("thêm dòng 'Dòng' vào bảng Tasks", release())
    assert plan is not None
    assert plan.operations[0].rows[0].values == {"p-name": "Dòng"}


def test_only_new_general_rows_are_kept() -> None:
    plan = keep_general_rows(
        drafted(["Dòng", "chuẩn bị changelog", "Viết release note", "Viết release note", "Kiểm thử", "A", "B"]),
        release(), release().databases[0], 3,
    )
    assert plan.status == "PLAN_READY"
    assert [row.values for row in plan.operations[0].rows] == [
        {"p-name": "Viết release note"}, {"p-name": "Kiểm thử"}, {"p-name": "A"},
    ]


def test_nothing_usable_is_asked_back() -> None:
    plan = keep_general_rows(drafted(["Dòng", "Chuẩn bị changelog"]), release(), release().databases[0], 3)
    assert plan.status == "NEED_MORE_CONTEXT"
    assert plan.operations == []


def test_the_model_writes_the_rows_and_code_keeps_general_ones() -> None:
    answer = {"operations": [{"type": "CREATE_DATABASE_ROWS", "databaseId": "db-tasks", "rows": [
        {"values": {"p-name": "Viết release note", "p-status": "o-done"}},
        {"values": {"p-name": "Kiểm thử hồi quy", "p-status": None}},
        {"values": {"p-name": "Gửi thông báo", "p-status": "o-todo"}},
    ]}]}
    provider = FakeLLMProvider([json.dumps(answer)])
    response = asyncio.run(ModificationPlannerService(provider).process(
        ModificationPlannerRequest(instruction="thêm 2 dòng vào bảng Tasks", context=release())))
    assert len(provider.calls) == 1
    assert "Tạo đúng 2 dòng mới" in provider.calls[0]["user_prompt"]
    assert [row.values for row in response.result.operations[0].rows] == [
        {"p-name": "Viết release note"}, {"p-name": "Kiểm thử hồi quy"},
    ]


def rows_answer(*rows: dict) -> str:
    return json.dumps({"operations": [{"type": "CREATE_DATABASE_ROWS", "databaseId": "db-tasks",
                                       "rows": [{"values": row} for row in rows]}]})


def test_an_empty_table_on_a_named_page_is_written_by_the_model() -> None:
    provider = FakeLLMProvider([rows_answer(
        {"p-name": "Chuẩn bị changelog", "p-status": "o-todo"}, {"p-name": "Kiểm thử hồi quy"}, {"p-name": "Dòng"},
    )])
    response = asyncio.run(ModificationPlannerService(provider).process(
        ModificationPlannerRequest(instruction="thêm 2 dòng vào bảng Tasks", context=empty_release())))
    assert len(provider.calls) == 1
    prompt = provider.calls[0]["user_prompt"]
    assert "Tạo đúng 2 dòng mới" in prompt and "Bảng chưa có dòng" in prompt
    assert all(name in prompt for name in ("Release 2.0", "Tasks", "Trạng thái"))
    assert response.result.status == "PLAN_READY"
    assert [row.values for row in response.result.operations[0].rows] == [
        {"p-name": "Chuẩn bị changelog"}, {"p-name": "Kiểm thử hồi quy"},
    ]


@pytest.mark.parametrize(("title", "table"), [("Untitled", "Table"), ("", "Database"), ("Trang mới", "Table 2")])
def test_an_empty_table_without_a_topic_is_asked_back_without_the_model(title, table) -> None:
    provider = FakeLLMProvider([])
    response = asyncio.run(ModificationPlannerService(provider).process(ModificationPlannerRequest(
        instruction=f"thêm dòng vào bảng {table}", context=empty_release(title, table))))
    assert provider.calls == []
    assert (response.provider, response.model) == ("rules", "unnamed-rows-v1")
    assert response.result.status == "NEED_MORE_CONTEXT"
    assert f"thêm 2 dòng vào bảng {table}: A, B" in response.result.contextRequests[0].question


@pytest.mark.parametrize(("title", "table"), [("Untitled", "Activities"), ("Kế hoạch marketing tháng 12", "Table")])
def test_either_a_page_title_or_a_table_name_is_a_topic(title, table) -> None:
    provider = FakeLLMProvider([rows_answer({"p-name": "Lên ý tưởng"})])
    response = asyncio.run(ModificationPlannerService(provider).process(ModificationPlannerRequest(
        instruction=f"thêm dòng vào bảng {table}", context=empty_release(title, table))))
    assert len(provider.calls) == 1
    assert response.result.operations[0].rows[0].values == {"p-name": "Lên ý tưởng"}


def test_an_empty_table_the_model_cannot_fill_is_asked_back() -> None:
    provider = FakeLLMProvider([rows_answer({"p-name": "Dòng"}, {"p-name": ""})])
    response = asyncio.run(ModificationPlannerService(provider).process(
        ModificationPlannerRequest(instruction="thêm dòng vào bảng Tasks", context=empty_release())))
    assert response.result.status == "NEED_MORE_CONTEXT"
    assert response.result.operations == []


def test_named_rows_still_skip_the_model() -> None:
    provider = FakeLLMProvider([])
    response = asyncio.run(ModificationPlannerService(provider).process(
        ModificationPlannerRequest(instruction="thêm task Viết test API vào bảng Tasks", context=release())))
    assert provider.calls == []
    assert response.result.operations[0].rows[0].values == {"p-name": "Viết test API"}
