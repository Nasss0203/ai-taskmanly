import pytest

from app.modules.page_composition.schemas.page_composition_schema import PageCompositionDraft
from app.modules.page_composition.services.database_blocks import complete_databases

MEALS = "mình muốn theo dõi tiền ăn trong tháng, làm cho mình một trang có bảng ghi tên món, số tiền, ngày"


def text(ref: str, value: str) -> dict:
    return {"ref": ref, "type": "TEXT", "content": {"text": value}}


def meal_draft(table_name: str = "Meal Expenses", extra: list[dict] | None = None) -> PageCompositionDraft:
    return PageCompositionDraft.model_validate({
        "schemaVersion": 1, "type": "PAGE_COMPOSITION", "page": {"title": "Theo dõi tiền ăn trong tháng"},
        "blocks": [
            {"ref": "h", "type": "HEADER", "content": {"text": "Theo dõi chi tiêu tiền ăn trong tháng"},
             "styleConfig": {"level": 1}},
            text("intro", "Danh sách các món ăn và chi phí trong tháng"),
            text("name", "Món ăn: [Tên món]"),
            {"ref": "view", "type": "DATABASE_VIEW", "databaseRef": "db", "viewRef": "v"},
            text("cost", "Số tiền: [Số tiền]"),
            text("date", "Ngày: [Ngày]"),
            *(extra or []),
        ],
        "databases": [{
            "ref": "db", "name": table_name,
            "properties": [{"ref": "p0", "name": "Meal Name", "type": "TITLE"},
                           {"ref": "p1", "name": "Cost", "type": "NUMBER"},
                           {"ref": "p2", "name": "Date", "type": "DATE"}],
            "views": [{"ref": "v", "name": "Table View", "type": "TABLE"}], "rows": [],
        }],
    })


def columns(draft: PageCompositionDraft) -> list[tuple[str, str]]:
    return [(prop.name, prop.type) for prop in draft.databases[0].properties]


def texts(draft: PageCompositionDraft) -> list[str]:
    return [block.content.text for block in draft.blocks if block.type == "TEXT"]


def test_columns_listed_after_the_table_keep_the_users_words() -> None:
    result = complete_databases(meal_draft(), MEALS)
    assert columns(result) == [("Tên món", "TITLE"), ("Số tiền", "NUMBER"), ("Ngày", "DATE")]
    assert result.databases[0].name == "Bảng"


def test_placeholder_lines_are_dropped() -> None:
    result = complete_databases(meal_draft(), MEALS)
    assert not any("[" in line for line in texts(result))
    assert "Danh sách các món ăn và chi phí trong tháng" in texts(result)


@pytest.mark.parametrize("sentence", [
    "làm cho mình một trang có bảng gồm tên món, số tiền, ngày",
    "làm cho mình một trang có bảng với tên món, số tiền và ngày",
    "tạo trang Tiền ăn có bảng Chi tiêu ghi tên món, số tiền, ngày",
])
def test_other_ways_of_listing_after_the_table(sentence: str) -> None:
    assert [name for name, _ in columns(complete_databases(meal_draft(), sentence))] == ["Tên món", "Số tiền", "Ngày"]


def test_the_column_word_path_is_unchanged() -> None:
    result = complete_databases(meal_draft(), "tạo trang Tiền ăn có bảng với các cột Món, Giá, Hôm")
    assert columns(result) == [("Món", "TITLE"), ("Giá", "NUMBER"), ("Hôm", "DATE")]


def test_columns_stay_when_the_count_differs() -> None:
    result = complete_databases(meal_draft(), "làm cho mình một trang có bảng ghi tên món, số tiền")
    assert columns(result) == [("Meal Name", "TITLE"), ("Cost", "NUMBER"), ("Date", "DATE")]
    assert result.databases[0].name == "Meal Expenses"


def test_brackets_inside_real_text_are_kept() -> None:
    line = "Mang theo [sạc dự phòng] và nước"
    result = complete_databases(meal_draft(extra=[text("note", line)]), MEALS)
    assert line in texts(result)


def test_a_vietnamese_table_name_is_kept() -> None:
    assert complete_databases(meal_draft("Chi tiêu"), MEALS).databases[0].name == "Chi tiêu"


def test_a_sentence_without_a_table_keeps_the_columns() -> None:
    result = complete_databases(meal_draft(), "làm cho mình một trang ghi tên món, số tiền, ngày")
    assert [name for name, _ in columns(result)] == ["Meal Name", "Cost", "Date"]
