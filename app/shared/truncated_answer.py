import re

SHORTENED_NOTE_VI = "(Câu trả lời đã được rút gọn.)"
SHORTENED_NOTE_EN = "(This answer was shortened.)"
COMPLETE_END = re.compile(r"[.!?…][\"”'’)\]*]*(?=\s|$)|\n")
LIST_NUMBER_END = re.compile(r"(?:^|[\n:;,.!?])\s*\**\d{1,2}\.$")


def complete_part(text: str) -> str:
    end = 0
    for match in COMPLETE_END.finditer(text):
        if not LIST_NUMBER_END.search(text[:match.end()]):
            end = match.end()
    return text[:end].strip()


def with_shortened_note(answer: str, english: bool) -> str:
    return f"{answer}\n\n{SHORTENED_NOTE_EN if english else SHORTENED_NOTE_VI}"
