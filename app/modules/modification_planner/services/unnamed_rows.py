import re

from app.modules.modification_planner.schemas.modification_planner_schema import (
    AiModificationPlan,
    AiPageContext,
    AiPageContextDatabase,
)
from app.modules.modification_planner.services.sentence_text import QUOTES, Folded, command_text, text_key
from app.modules.modification_planner.services.todo_status import PLAN_ADAPTER

UNNAMED_ROWS_MODEL = "unnamed-rows-v1"
DEFAULT_ROWS = 3
MAX_ROWS = 5
GENERAL_TYPES = ("TITLE", "TEXT")
COUNT_WORDS = {"mot": 1, "hai": 2, "ba": 3, "bon": 4, "nam": 5}

DEFAULT_PAGE = re.compile(r"^(?:|untitled|new page|khong co tieu de|chua dat ten|trang moi|trang chua co ten)$")
GENERIC_TABLE = re.compile(r"^(?:bang|table|database|co so du lieu|du lieu|data)(?:\s+\d+)?$")
ROW_WORD = r"(?:dong|hang|rows?|du lieu|data|muc|items?|ban ghi|tasks?)"
ROW_ONLY = re.compile(rf"^{ROW_WORD}(?:\s+{ROW_WORD})*(?:\s+(?:mau|moi|nua|new|more))?$")
UNNAMED = re.compile(
    r"^(?:tao them|them|bo sung|dien them|dien|ghi them|add)\s+"
    r"(?:(?P<count>\d+|mot|hai|ba|bon|nam|vai|mot vai|mot so|some|a few)\s+)?"
    rf"{ROW_WORD}(?:\s+{ROW_WORD})*(?:\s+(?:mau|moi|nua|new|more))?\s+"
    r"(?:vao|cho|trong|to|into)\s+(?:trong\s+)?(?:the\s+)?(?:bang|table)\s+"
    r"(?P<table>.+?)(?:\s+table)?(?:\s+(?:o|tren)\s+trang\s+.+)?$"
)


def is_row_word(name: str) -> bool:
    return ROW_ONLY.fullmatch(text_key(name)) is not None


def unnamed_rows(instruction: str, context: AiPageContext) -> tuple[AiPageContextDatabase, int] | None:
    folded = Folded(command_text(instruction))
    match = UNNAMED.match(folded.value)
    if match is None:
        return None
    table = folded.original(*match.span("table")).strip(" ." + QUOTES)
    same = [db for db in context.databases if text_key(db.name) == text_key(table)]
    if len(same) != 1:
        return None
    count = match.group("count")
    wanted = int(count) if count and count.isdigit() else COUNT_WORDS.get(count or "", DEFAULT_ROWS)
    return same[0], max(1, min(wanted, MAX_ROWS))


def has_rows(database: AiPageContextDatabase, context: AiPageContext) -> bool:
    total = next((row.total for row in context.completeness.rows if row.databaseId == database.id), 0)
    return bool(database.rows) or total > 0


def has_topic(database: AiPageContextDatabase, context: AiPageContext) -> bool:
    return not (DEFAULT_PAGE.fullmatch(text_key(context.page.title)) and GENERIC_TABLE.fullmatch(text_key(database.name)))


def ask_for_rows(context: AiPageContext, database: AiPageContextDatabase, reason: str) -> AiModificationPlan:
    return PLAN_ADAPTER.validate_python({
        "schemaVersion": 1, "type": "AI_MODIFICATION_PLAN", "pageId": context.page.id,
        "status": "NEED_MORE_CONTEXT", "summary": f'Chưa biết thêm dòng gì vào bảng "{database.name}"',
        "operations": [],
        "contextRequests": [{
            "reason": "MISSING_RESOURCE_CONTEXT",
            "description": reason,
            "question": f"Bạn muốn thêm dòng gì? Ví dụ: thêm 2 dòng vào bảng {database.name}: A, B",
        }],
    })


def keep_general_rows(
    plan: AiModificationPlan, context: AiPageContext, database: AiPageContextDatabase, count: int,
) -> AiModificationPlan:
    general = {prop.id for prop in database.properties if prop.type in GENERAL_TYPES}
    title = next((prop.id for prop in database.properties if prop.type == "TITLE"), None)
    seen = {text_key(str(row.values.get(title) or "")) for row in database.rows} if title else set()
    rows = []
    for operation in plan.operations:
        if operation.type != "CREATE_DATABASE_ROWS" or operation.databaseId != database.id:
            continue
        for row in operation.rows:
            name = row.values.get(title) if title else None
            key = text_key(name) if isinstance(name, str) else ""
            if not key or key in seen or is_row_word(name):
                continue
            seen.add(key)
            rows.append({"values": {ref: value for ref, value in row.values.items() if ref in general}})
    if not rows:
        return ask_for_rows(context, database, f'AI chưa tạo được dòng mới hợp lệ cho bảng "{database.name}".')
    return PLAN_ADAPTER.validate_python({
        "schemaVersion": 1, "type": "AI_MODIFICATION_PLAN", "pageId": context.page.id,
        "status": "PLAN_READY", "summary": plan.summary,
        "operations": [{"type": "CREATE_DATABASE_ROWS", "databaseId": database.id, "rows": rows[:count]}],
    })
