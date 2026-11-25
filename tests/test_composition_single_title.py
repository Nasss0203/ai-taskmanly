import asyncio
import json
import logging

import pytest

from app.core.exceptions import LLMProviderError
from app.llm.providers.fallback import FallbackLLMProvider
from app.modules.page_composition.schemas.page_composition_schema import (
    PageCompositionDraft,
    PageCompositionRequest,
)
from app.modules.page_composition.services import PageCompositionService
from app.modules.page_composition.services.database_blocks import single_title_per_database
from tests.fakes.fake_async_llm_provider import FakeLLMProvider

GYM = ("mình cần một trang để lên kế hoạch tập gym trong tuần, có bảng ghi buổi tập "
       "với các cột ngày, nhóm cơ, số hiệp")


def table(ref: str, columns: list[tuple[str, str]], rows: list[dict] | None = None) -> dict:
    return {"ref": ref, "name": f"Bảng {ref}",
            "properties": [{"ref": f"{ref}_p{index}", "name": name, "type": kind}
                           for index, (name, kind) in enumerate(columns)],
            "views": [{"ref": f"{ref}_v", "name": "Bảng", "type": "TABLE"}], "rows": rows or []}


def page(*databases: dict) -> dict:
    return {"schemaVersion": 1, "type": "PAGE_COMPOSITION", "page": {"title": "Kế hoạch tập gym"},
            "blocks": [{"ref": "h", "type": "HEADER", "content": {"text": "Kế hoạch tập gym"},
                        "styleConfig": {"level": 1}},
                       *[{"ref": f"view_{db['ref']}", "type": "DATABASE_VIEW", "databaseRef": db["ref"],
                          "viewRef": f"{db['ref']}_v"} for db in databases]],
            "databases": list(databases)}


def types(draft: PageCompositionDraft) -> list[list[tuple[str, str]]]:
    return [[(prop.name, prop.type) for prop in db.properties] for db in draft.databases]


GYM_TABLE = [("Ngày", "TITLE"), ("Nhóm cơ", "TITLE"), ("Số hiệp", "NUMBER")]


def test_a_second_title_column_becomes_text() -> None:
    result = single_title_per_database(PageCompositionDraft.model_validate(page(table("gym", GYM_TABLE))))
    assert types(result) == [[("Ngày", "TITLE"), ("Nhóm cơ", "TEXT"), ("Số hiệp", "NUMBER")]]


def test_the_first_title_in_the_list_is_kept_even_when_it_is_not_the_first_column() -> None:
    draft = page(table("b", [("Số tiền", "NUMBER"), ("Món", "TITLE"), ("Ghi chú", "TITLE")]))
    result = single_title_per_database(PageCompositionDraft.model_validate(draft))
    assert types(result) == [[("Số tiền", "NUMBER"), ("Món", "TITLE"), ("Ghi chú", "TEXT")]]


def test_three_titles_keep_only_the_first() -> None:
    draft = page(table("a", [("A", "TITLE"), ("B", "TITLE"), ("C", "TITLE")]))
    result = single_title_per_database(PageCompositionDraft.model_validate(draft))
    assert types(result) == [[("A", "TITLE"), ("B", "TEXT"), ("C", "TEXT")]]


@pytest.mark.parametrize("columns", [
    [("Ngày", "TITLE"), ("Nhóm cơ", "TEXT"), ("Số hiệp", "NUMBER")],
    [("Ngày", "DATE"), ("Số hiệp", "NUMBER")],
])
def test_a_table_with_at_most_one_title_is_untouched(columns) -> None:
    draft = PageCompositionDraft.model_validate(page(table("a", columns)))
    assert single_title_per_database(draft) is draft


def test_a_page_without_tables_is_untouched() -> None:
    draft = PageCompositionDraft.model_validate(page())
    assert single_title_per_database(draft) is draft


def test_row_values_of_a_demoted_column_are_kept() -> None:
    rows = [{"ref": "r1", "values": {"a_p0": "Thứ Hai", "a_p1": "Ngực", "a_p2": 4}}]
    result = single_title_per_database(PageCompositionDraft.model_validate(page(table("a", GYM_TABLE, rows))))
    assert result.databases[0].rows[0].values == {"a_p0": "Thứ Hai", "a_p1": "Ngực", "a_p2": 4}
    assert types(result) == [[("Ngày", "TITLE"), ("Nhóm cơ", "TEXT"), ("Số hiệp", "NUMBER")]]


class Failing:
    provider_name = "gemini"
    model_name = "gemini-test"

    async def generate(self, system_prompt, user_prompt, max_new_tokens=300, response_schema=None):
        raise LLMProviderError("Gemini rejected the request.")

    async def close(self) -> None:
        return None


class Backup(FakeLLMProvider):
    provider_name = "ollama"
    model_name = "qwen3:4b-instruct"


def test_the_backup_draft_with_two_titles_reaches_the_backend_with_one(caplog) -> None:
    caplog.set_level(logging.INFO, logger="app.modules.page_composition.services.page_composition_service")
    service = PageCompositionService(FallbackLLMProvider(Failing(), Backup([json.dumps(page(table("gym", GYM_TABLE)))])))
    response = asyncio.run(service.process(PageCompositionRequest(instruction=GYM)))
    assert types(response.result) == [[("Ngày", "TITLE"), ("Nhóm cơ", "TEXT"), ("Số hiệp", "NUMBER")]]
    assert (response.provider, response.model) == ("ollama", "qwen3:4b-instruct")
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("page_composition_succeeded")]
    assert len(lines) == 1
    assert "provider=ollama model=qwen3:4b-instruct" in lines[0]
