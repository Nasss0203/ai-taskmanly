import copy
import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.modules.modification_planner.services.block_text import EDITABLE_TYPES
from app.modules.modification_planner.services.explicit_content import _KINDS, parse_explicit_blocks
from app.modules.modification_planner.services.explicit_plan import _block
from app.modules.modification_planner.services.todo_status import PLAN_ADAPTER
from app.shared.block_kinds import BLOCK_KINDS_FILE, block_kinds, enabled_types, insertable_kinds, kind_pattern
from app.shared.vi_vocabulary import load, same_vocabulary
from tests.test_ask_page_for_edits import classify

NESTJS_COPY = (Path(__file__).resolve().parents[2] / "be-task-management" / "src" / "modules" / "ai_assistant"
               / "application" / "services" / "ai-block-kinds.json")
SHAPES = {"list", "header", "todo", "text", "none"}


def test_every_kind_is_complete_and_its_words_are_its_own() -> None:
    seen: set[str] = set()
    for kind in block_kinds():
        assert set(kind) == {"name", "type", "shape", "words", "insert", "label", "enabled"}, kind["name"]
        assert kind["shape"] in SHAPES and kind["words"]
        assert not seen & set(kind["words"]), kind["name"]
        seen |= set(kind["words"])


def test_python_and_nestjs_files_are_the_same() -> None:
    if not NESTJS_COPY.exists():
        pytest.skip("be-task-management is not next to this repository")
    assert same_vocabulary(load(BLOCK_KINDS_FILE), load(NESTJS_COPY))


def test_one_word_of_difference_is_found() -> None:
    data = load(BLOCK_KINDS_FILE)
    changed = copy.deepcopy(data)
    changed["kinds"][0]["words"].append("thêm một từ")
    assert not same_vocabulary(data, changed)


def test_kind_pattern_reads_marked_and_unmarked_spellings() -> None:
    header = re.compile(rf"^{kind_pattern('HEADER')}$")
    assert header.match("tiêu đề") and header.match("tieu de") and header.match("heading")
    assert not header.match("to-do")


def test_catalog_drives_the_insert_kinds_and_editable_types() -> None:
    assert [name for name, _ in _KINDS] == list(insertable_kinds()) == [
        "LIST", "HEADER", "TODO", "QUOTE", "TEXT", "TOGGLE", "CALLOUT", "BULLETED_LIST", "NUMBERED_LIST", "DIVIDER"]
    assert set(enabled_types()) == set(EDITABLE_TYPES) | {"DIVIDER"}


NEW_KIND_SENTENCES = [
    ("thêm toggle với tên Nam đi", [("TOGGLE", "Nam")]),
    ("thêm 1 toggle có tên là FAQ", [("TOGGLE", "FAQ")]),
    ("them toggle Cau hoi thuong gap", [("TOGGLE", "Cau hoi thuong gap")]),
    ("thêm callout Nhớ mang laptop", [("CALLOUT", "Nhớ mang laptop")]),
    ("thêm bulleted list Mua sữa", [("BULLETED_LIST", "Mua sữa")]),
    ("thêm gạch đầu dòng Mua sữa", [("BULLETED_LIST", "Mua sữa")]),
    ("thêm numbered list Bước 1", [("NUMBERED_LIST", "Bước 1")]),
    ("thêm divider", [("DIVIDER", "")]),
    ("thêm đường kẻ vào cuối trang", [("DIVIDER", "")]),
    ("thêm 1 heading có tên là Hôm nay ăn gì", [("HEADER", "Hôm nay ăn gì")]),
    ("thêm toggle A và heading B", [("TOGGLE", "A"), ("HEADER", "B")]),
]


@pytest.mark.parametrize(("instruction", "expected"), NEW_KIND_SENTENCES)
def test_new_kinds_are_read_by_rule(instruction, expected) -> None:
    assert parse_explicit_blocks(instruction) == expected


@pytest.mark.parametrize("instruction", ["thêm toggle", "thêm toggle có tên là", "thêm divider Ghi chú"])
def test_a_kind_without_its_content_is_left_to_the_model(instruction) -> None:
    assert parse_explicit_blocks(instruction) is None


def test_naming_words_stay_in_plain_content() -> None:
    assert parse_explicit_blocks("thêm ghi chú tên là Lan") == [("TEXT", "Tên là Lan")]
    assert parse_explicit_blocks("thêm heading Kế hoạch đi") == [("HEADER", "Kế hoạch đi")]


def test_a_plan_holds_the_new_blocks_by_shape() -> None:
    blocks = [_block(kind, text) for kind, text in
              [("TOGGLE", "A"), ("CALLOUT", "B"), ("BULLETED_LIST", "C"), ("NUMBERED_LIST", "D"), ("DIVIDER", "")]]
    assert blocks[-1] == {"type": "DIVIDER", "content": {}}
    plan = PLAN_ADAPTER.validate_python({
        "schemaVersion": 1, "type": "AI_MODIFICATION_PLAN", "pageId": "page-1", "status": "PLAN_READY",
        "summary": "thêm block",
        "operations": [{"type": "INSERT_BLOCKS", "parentBlockId": None, "afterBlockId": None, "blocks": blocks}],
    })
    assert [block.type for block in plan.operations[0].blocks] == [
        "TOGGLE", "CALLOUT", "BULLETED_LIST", "NUMBERED_LIST", "DIVIDER"]


def test_a_divider_with_text_is_not_a_plan() -> None:
    with pytest.raises(ValidationError):
        PLAN_ADAPTER.validate_python({
            "schemaVersion": 1, "type": "AI_MODIFICATION_PLAN", "pageId": "page-1", "status": "PLAN_READY",
            "summary": "x", "operations": [{"type": "INSERT_BLOCKS", "parentBlockId": None, "afterBlockId": None,
                                            "blocks": [{"type": "DIVIDER", "content": {"text": "x"}}]}],
        })


@pytest.mark.parametrize("instruction", ["thêm toggle Câu hỏi thường gặp", "thêm callout Nhớ mang laptop",
                                         "thêm numbered list Bước 1", "thêm divider"])
def test_a_new_kind_without_a_page_asks_which_page(instruction) -> None:
    found = classify(instruction, "UNCLEAR")
    assert (found.intent, found.needsClarification) == ("MODIFY_PAGE", True)


def test_a_new_kind_with_an_open_page_edits_that_page() -> None:
    assert classify("thêm toggle với tên Nam đi", "MODIFY_PAGE", page_id="page-1").intent == "MODIFY_PAGE"
