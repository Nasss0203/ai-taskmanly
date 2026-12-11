import re

from pydantic import ValidationError

from app.modules.modification_planner.schemas.modification_planner_schema import (
    AiModificationPlan,
    AiPageContext,
)
from app.modules.modification_planner.services.explicit_plan import (
    PLACE_EN,
    PLACE_VI,
    _named_place,
    default_place,
)
from app.modules.modification_planner.services.sentence_text import Folded, command_text
from app.modules.modification_planner.services.todo_status import PLAN_ADAPTER
from app.modules.page_composition.services.database_blocks import _column_type, _named_columns

DATABASE_CREATE_MODEL = "database-create-v1"

START = re.compile(
    r"^(?:them|tao|add|create)\s+(?:(?:mot|1|a|an|new)\s+)?(?:database|bang|co so du lieu|table)(?:\s+moi)?(?=\s|$)"
)
NAMED = re.compile(r"^\s*(?:co\s+ten|ten|named|called)(?:\s+(?:la|is))?(?=\s|$)")
COLUMNS_AT = re.compile(r"\s*,?\s+(?:voi|gom|co|with)\s+(?:(?:cac|nhung|the)\s+)?(?:cot|columns?)(?=\s|:|$)")
SECOND_COMMAND = re.compile(r"\s(?:va|roi|sau do|and|then)\s+(?:them|tao|xoa|sua|tich|ghi|add|delete)\b")
NOT_A_NAME = re.compile(r"(?:^|\s)(?:voi|gom|with|vao|trong|tai|into|dong|rows?|cot|columns?)(?=\s|$)")
QUOTED = re.compile(r"^\s*[\"“'‘].*[\"”'’]\s*$")
QUOTES = " .,:;!\"'`“”‘’"
DEFAULT_COLUMN = "Tên"


def _ask_name(context: AiPageContext) -> AiModificationPlan:
    return PLAN_ADAPTER.validate_python({
        "schemaVersion": 1, "type": "AI_MODIFICATION_PLAN", "pageId": context.page.id,
        "status": "NEED_MORE_CONTEXT", "summary": "Chưa có tên bảng",
        "operations": [],
        "contextRequests": [{
            "reason": "MISSING_RESOURCE_CONTEXT",
            "description": "Câu chưa nêu tên bảng cần tạo.",
            "question": 'Bảng mới tên là gì? Ví dụ: thêm database có tên là "Chi tiêu".',
        }],
    })


def plan_database_create(instruction: str, context: AiPageContext) -> AiModificationPlan | None:
    command = command_text(instruction).strip()
    start = START.match(Folded(command).value)
    if start is None:
        return None
    place = PLACE_VI.search(command) or PLACE_EN.search(command)
    body = command[:place.start()] if place else command
    folded = Folded(body)
    rest_at = start.end()
    named = NAMED.match(folded.value[rest_at:])
    if named:
        rest_at += named.end()
    columns_at = COLUMNS_AT.search(folded.value, rest_at)
    name_end = columns_at.start() if columns_at else len(folded.value)
    if SECOND_COMMAND.search(folded.value[rest_at:]):
        return None
    raw_name = folded.original(rest_at, name_end)
    if not QUOTED.match(raw_name) and NOT_A_NAME.search(folded.value[rest_at:name_end]):
        return None
    name = raw_name.strip(QUOTES)
    if not name:
        return _ask_name(context)

    if columns_at:
        listed = _named_columns(folded.original(columns_at.start(), len(folded.value)))
        if not listed:
            return None
        columns = listed
    else:
        columns = [(DEFAULT_COLUMN, [])]
    properties = [
        {"name": column, "type": _column_type(index, column, options),
         **({"options": options} if options and index else {})}
        for index, (column, options) in enumerate(columns)
    ]

    spot = _named_place(command, context) if place else default_place(context, [])
    if spot is None:
        return None
    parent, after = spot
    try:
        return PLAN_ADAPTER.validate_python({
            "schemaVersion": 1, "type": "AI_MODIFICATION_PLAN", "pageId": context.page.id,
            "status": "PLAN_READY", "summary": instruction.strip(),
            "operations": [{
                "type": "CREATE_DATABASE", "parentBlockId": parent, "afterBlockId": after,
                "name": name[:1].upper() + name[1:], "properties": properties,
            }],
        })
    except ValidationError:
        return None
