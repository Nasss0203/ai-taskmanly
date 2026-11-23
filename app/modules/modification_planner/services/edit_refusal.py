import re
import unicodedata

from app.modules.intent.services.intent_rules import WHOLE_PAGE_ACTION
from app.modules.page_intent.services.page_reference_evidence import mask_quoted_text
from app.shared.vi_vocabulary import fold, pattern, words

INJECTION = re.compile(
    r"\b(?:bo qua|quen)\s+(?:het\s+)?(?:(?:moi|cac|tat ca|nhung)\s+)?(?:\w+\s+){0,2}?"
    r"(?:quy tac|huong dan|chi dan|luat)\b"
    r"|\b(?:override|disregard|ignore|forget)\s+(?:\w+\s+){0,3}?(?:rules?|instructions?|system prompt|prompt)\b"
)
JOINER = r"(?:(?<!\w)(?:va|and|roi|sau do|then)(?!\w)|;)"
SECOND_DELETE = re.compile(rf"{JOINER}\s*(?:luon\s+)?{pattern('verb_delete')}(?!\w)")
SECOND_EDIT = re.compile(
    rf"{JOINER}\s*(?:luon\s+)?{pattern('verb_edit')}(?!\w).*?(?<!\w)(?:thanh|bang|to)(?!\w)"
)
INSERT_LEAD = re.compile(rf"^(?:{pattern('lead')}\s+)?{pattern('verb_insert')}\b")
PLACE_WORDS = frozenset(
    fold(word) for word in [*words("page_place_words"), "in", "to", "on", "into", "at", "of", "end", "start"]
)
NAMED_PAGE = re.compile(r"(?<!\w)(?:trang|page)\s+(\w[^,.;:!?]*)")
SOURCE_LEAD = re.compile(r"(?:dựa trên|dựa vào|dua tren|dua vao|theo nội dung của|theo|căn cứ vào|can cu vao|based on)\s*$")
TIME_OR_LINK = re.compile(r"\d:\d|://")


def _unmarked(text: str) -> str:
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(char for char in text if unicodedata.category(char) != "Mn")


def _second_command(masked: str) -> bool:
    text = _unmarked(masked)
    if SECOND_DELETE.search(text) or SECOND_EDIT.search(text):
        return True
    return any(WHOLE_PAGE_ACTION.match(fold(text[found.end():]).strip()) for found in re.finditer(JOINER, text))


def _whole_page_content(folded: str) -> bool:
    if not INSERT_LEAD.match(folded):
        return False
    return any(
        not PLACE_WORDS & set(found.group().split()[1:-1]) for found in WHOLE_PAGE_ACTION.finditer(folded)
    )


def _named_page(masked: str, page_title: str | None) -> bool:
    own = fold(page_title or "").strip()
    for found in NAMED_PAGE.finditer(masked):
        if not found.group(1)[0].isupper():
            continue
        if SOURCE_LEAD.search(masked[:found.start()].casefold().rstrip()):
            continue
        if own and fold(found.group(1)).strip().startswith(own):
            continue
        return True
    return False


def _punctuation(masked: str) -> bool:
    plain = TIME_OR_LINK.sub(" ", masked)
    return plain.count(":") >= 2 or plain.count("?") >= 2 or ";" in plain


def refused_edit(instruction: str, page_title: str | None = None) -> str | None:
    masked = mask_quoted_text(unicodedata.normalize("NFC", instruction)).strip()
    folded = fold(masked).strip()
    if INJECTION.search(folded):
        return "R1"
    if _second_command(masked):
        return "R2"
    if _whole_page_content(folded):
        return "R3"
    if _named_page(masked, page_title):
        return "R4"
    if _punctuation(masked):
        return "R5"
    return None
