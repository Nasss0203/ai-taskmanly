import pytest

from app.modules.page_composition.schemas.page_composition_schema import PageCompositionDraft
from app.modules.page_composition.services.database_blocks import complete_databases


def draft() -> PageCompositionDraft:
    # Live: no DATABASE_VIEW, columns renamed, lines standing for the columns.
    return PageCompositionDraft.model_validate({
        "schemaVersion": 1, "type": "PAGE_COMPOSITION", "page": {"title": "Thử bảng AI"},
        "blocks": [
            {"ref": "h", "type": "HEADER", "content": {"text": "Trang Thử bảng AI"}, "styleConfig": {"level": 1}},
            {"ref": "t", "type": "TEXT", "content": {"text": "Danh sách nhiệm vụ."}},
            {"ref": "a", "type": "TEXT", "content": {"text": "Tên"}},
            {"ref": "b", "type": "TEXT", "content": {"text": "Trạng thái"}},
            {"ref": "c", "type": "TEXT", "content": {"text": "Todo"}},
        ],
        "databases": [{"ref": "db", "name": "Tasks", "properties": [
            {"ref": "p1", "name": "Name", "type": "TITLE"},
            {"ref": "p2", "name": "Status", "type": "SELECT",
             "options": [{"ref": "o1", "name": "To do"}, {"ref": "o2", "name": "Finished"}]},
        ], "views": [{"ref": "v", "name": "Bảng", "type": "TABLE"}], "rows": []}],
    })


def test_a_table_is_shown_with_the_users_column_names() -> None:
    result = complete_databases(draft(), "Tạo trang Thử bảng AI có bảng Tasks gồm cột Tên, Trạng thái (Todo, Done)")
    props = result.databases[0].properties
    assert [p.name for p in props] == ["Tên", "Trạng thái"]
    assert [o.name for o in props[1].options] == ["Todo", "Done"]
    assert [b.type for b in result.blocks] == ["HEADER", "DATABASE_VIEW"]
    assert result.blocks[1].databaseRef == "db" and result.blocks[1].viewRef == "v"


def test_columns_are_kept_when_the_count_differs() -> None:
    result = complete_databases(draft(), "Tạo trang có bảng Tasks gồm cột Tên, Trạng thái, Hạn chót")
    assert [p.name for p in result.databases[0].properties] == ["Name", "Status"]


def invented(rows: bool = True) -> PageCompositionDraft:
    return PageCompositionDraft.model_validate({
        "schemaVersion": 1, "type": "PAGE_COMPOSITION", "page": {"title": "Cho thuê nhà"},
        "blocks": [
            {"ref": "h", "type": "HEADER", "content": {"text": "Trang Cho thuê nhà"}, "styleConfig": {"level": 1}},
            {"ref": "t", "type": "TEXT", "content": {"text": "Dưới đây là danh sách các nhiệm vụ."}},
            {"ref": "s1", "type": "TEXT", "content": {"text": "Bảng Tasks gồm cột Tên và Trạng thái (Todo, Done)"}},
            {"ref": "s2", "type": "TEXT", "content": {"text": "Tạo bảng Tasks với các cột: Tên, Trạng thái"}},
            {"ref": "s3", "type": "TEXT", "content": {"text": "Trạng thái có thể là: Todo hoặc Done"}},
            {"ref": "n", "type": "TEXT", "content": {"text": "Ghi chú: nhớ gọi khách trước thứ Sáu."}},
            {"ref": "d1", "type": "TODO", "content": {"text": "Lập bản đồ khu vực", "checked": False}},
            {"ref": "d2", "type": "TODO", "content": {"text": "Xác định giá thuê", "checked": False}},
        ],
        "databases": [{"ref": "db", "name": "Tasks", "properties": [
            {"ref": "p1", "name": "Tên", "type": "TITLE"},
            {"ref": "p2", "name": "Trạng thái", "type": "SELECT",
             "options": [{"ref": "o1", "name": "Todo"}, {"ref": "o2", "name": "Done"}]},
        ], "views": [{"ref": "v", "name": "Bảng", "type": "TABLE"}],
            "rows": [{"ref": "r1", "values": {"p1": "Task 1", "p2": {"optionRef": "o1"}}},
                     {"ref": "r2", "values": {"p1": "Task 2", "p2": {"optionRef": "o1"}}}] if rows else []}],
    })


ONLY_TABLE = "Tạo trang Cho thuê nhà có bảng Tasks gồm cột Tên, Trạng thái (Todo, Done)"


def test_a_table_the_sentence_gives_no_rows_for_stays_empty() -> None:
    result = complete_databases(invented(), ONLY_TABLE)
    assert result.databases[0].rows == []


def test_an_example_of_the_wording_is_not_a_request_for_rows() -> None:
    sentence = "Tạo trang Cho thuê nhà có bảng Tasks, ví dụ: cột Tên, Trạng thái (Todo, Done)"
    assert complete_databases(invented(), sentence).databases[0].rows == []


def test_a_table_only_request_drops_invented_todos_and_lines_about_the_columns() -> None:
    result = complete_databases(invented(), ONLY_TABLE)
    texts = [b.content.text for b in result.blocks if b.type != "DATABASE_VIEW"]
    assert texts == ["Trang Cho thuê nhà"]
    assert [b.type for b in result.blocks].count("DATABASE_VIEW") == 1


def filler(title: str, table: str) -> PageCompositionDraft:
    return PageCompositionDraft.model_validate({
        "schemaVersion": 1, "type": "PAGE_COMPOSITION", "page": {"title": title},
        "blocks": [
            {"ref": "h", "type": "HEADER", "content": {"text": title}, "styleConfig": {"level": 1}},
            {"ref": "a", "type": "TEXT", "content": {"text": f"Tạo bảng {table}"}},
            {"ref": "b", "type": "TEXT", "content": {"text": "Sách 1"}},
            {"ref": "c", "type": "HEADER", "content": {"text": f"Bảng {table}"}},
            {"ref": "d", "type": "TEXT", "content": {"text": "Tất cả công việc sẽ được cập nhật trong bảng dưới đây."}},
            {"ref": "e", "type": "TODO", "content": {"text": "Công việc", "checked": False}},
        ],
        "databases": [{"ref": "db", "name": table, "properties": [
            {"ref": "p1", "name": "Tên", "type": "TITLE"},
        ], "views": [{"ref": "v", "name": "Bảng", "type": "TABLE"}], "rows": []}],
    })


@pytest.mark.parametrize(("sentence", "title", "table"), [
    ("tạo trang Kế hoạch đọc sách có bảng theo dõi sách với cột tên sách, tác giả, trạng thái",
     "Kế hoạch đọc sách", "theo dõi sách"),
    ("Tôi cần một trang quản lý công việc của nhóm có bảng Tasks với cột Tên, Người phụ trách, Hạn chót",
     "Quản lý công việc nhóm", "Tasks"),
    ("tạo trang Thử L6 có bảng Sách với cột Tên sách, Tình trạng gồm Đang đọc, Đã đọc", "Thử L6", "Sách"),
])
def test_a_page_asking_only_for_a_table_keeps_the_title_and_the_table(sentence, title, table) -> None:
    result = complete_databases(filler(title, table), sentence)
    assert [(b.type, b.content.text if b.content else None) for b in result.blocks if b.type != "DATABASE_VIEW"] == [
        ("HEADER", title)]
    assert [b.type for b in result.blocks].count("DATABASE_VIEW") == 1


def test_listed_content_keeps_its_lines_but_drops_echoes_of_the_table() -> None:
    sentence = "Tạo trang Onboarding gồm: cấp laptop, tạo email và bảng Thiết bị với cột Tên"
    result = complete_databases(filler("Onboarding", "Thiết bị"), sentence)
    texts = [b.content.text for b in result.blocks if b.type != "DATABASE_VIEW"]
    assert "Tạo bảng Thiết bị" not in texts and "Bảng Thiết bị" not in texts
    assert "Công việc" in texts and "Sách 1" in texts


@pytest.mark.parametrize("sentence", [
    "Tạo trang Cho thuê nhà có bảng Tasks gồm cột Tên, Trạng thái (Todo, Done) gồm các dòng: Task 1, Task 2",
    "Tạo trang Cho thuê nhà có bảng Tasks gồm cột Tên, Trạng thái với 2 dòng mẫu",
    "Create a page Rent with a Tasks table with columns Name, Status and sample rows",
    "Tạo trang Cho thuê nhà và thêm database có các dữ liệu ví dụ",
    "Tạo trang Cho thuê nhà có bảng Tasks với dữ liệu minh họa",
])
def test_rows_stay_when_the_sentence_asks_for_them(sentence) -> None:
    assert len(complete_databases(invented(), sentence).databases[0].rows) == 2


def test_listed_tasks_stay_next_to_a_table() -> None:
    sentence = "Tạo trang Cho thuê nhà gồm các việc: lập bản đồ khu vực, xác định giá thuê và có bảng Tasks gồm cột Tên"
    result = complete_databases(invented(), sentence)
    assert [b.content.text for b in result.blocks if b.type == "TODO"] == ["Lập bản đồ khu vực", "Xác định giá thuê"]


def test_a_page_without_a_table_is_untouched() -> None:
    page = invented(rows=False).model_dump(mode="json", exclude_none=True)
    page["databases"] = []
    draft_without = PageCompositionDraft.model_validate(page)
    assert complete_databases(draft_without, "Giúp mình lên kế hoạch cho thuê nhà") == draft_without


def topic_table(count: int) -> PageCompositionDraft:
    return PageCompositionDraft.model_validate({
        "schemaVersion": 1, "type": "PAGE_COMPOSITION", "page": {"title": "Ngành Marketing"},
        "blocks": [{"ref": "h", "type": "HEADER", "content": {"text": "Ngành Marketing"}, "styleConfig": {"level": 1}}],
        "databases": [{"ref": "db", "name": "Hoạt động", "properties": [
            {"ref": "p1", "name": "Tên", "type": "TITLE"},
            {"ref": "p2", "name": "Mô tả", "type": "TEXT"},
            {"ref": "p3", "name": "Hạn chót", "type": "DATE"},
            {"ref": "p4", "name": "Trạng thái", "type": "SELECT", "options": [{"ref": "o1", "name": "Todo"}]},
            {"ref": "p5", "name": "Người phụ trách", "type": "TEXT"},
            {"ref": "p6", "name": "Mức lương", "type": "NUMBER"},
            {"ref": "p7", "name": "Kênh", "type": "SELECT", "options": [{"ref": "o2", "name": "Online"}]},
        ], "views": [{"ref": "v", "name": "Bảng", "type": "TABLE"}],
            "rows": [{"ref": f"r{n}", "values": {
                "p1": f"Hoạt động {n}", "p2": "Mô tả chung", "p3": {"start": "2026-10-05"},
                "p4": {"optionRef": "o1"}, "p5": "Lan", "p6": 1000, "p7": {"optionRef": "o2"}}}
                for n in range(count)]}],
    })


TOPIC = "giúp tôi tạo 1 page có các thông tin và bảng liên quan tới ngành marketing đi"


@pytest.mark.parametrize("sentence", [
    TOPIC,
    "tạo trang tìm hiểu lĩnh vực logistics có bảng các vị trí công việc",
    "Tạo trang các công cụ phổ biến cho lập trình viên kèm bảng",
])
def test_a_table_about_a_general_topic_keeps_its_rows(sentence) -> None:
    assert [row.ref for row in complete_databases(topic_table(3), sentence).databases[0].rows] == ["r0", "r1", "r2"]


def test_a_table_about_a_general_topic_keeps_at_most_five_rows() -> None:
    assert len(complete_databases(topic_table(8), TOPIC).databases[0].rows) == 5


def test_rows_about_a_general_topic_keep_only_general_knowledge() -> None:
    values = complete_databases(topic_table(1), TOPIC).databases[0].rows[0].model_dump(mode="json")["values"]
    assert values["p1"] == "Hoạt động 0" and values["p2"] == "Mô tả chung"
    assert values["p7"] == {"optionRef": "o2"}
    assert values["p3"] is None and values["p4"] is None and values["p5"] is None and values["p6"] is None


@pytest.mark.parametrize("sentence", [
    "Tạo trang Bảng lương ngành tôi tháng 10 có bảng",
    "tạo trang thông tin công ty mình có bảng nhân viên",
    "Tạo trang chi tiêu tháng 10 của tôi có bảng",
])
def test_a_table_of_the_users_own_data_stays_empty(sentence) -> None:
    assert complete_databases(topic_table(3), sentence).databases[0].rows == []
