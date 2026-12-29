import re

CODE = re.compile(r"(```.*?(?:```|$)|`[^`\n]*`)", re.DOTALL)
MARKDOWN = re.compile(r"(?<!\w)\*\*(?=\S)|(?<=\S)\*\*(?!\w)|^[ \t]*#{1,6}[ \t]+", re.MULTILINE)


def plain_answer(text: str) -> str:
    parts = CODE.split(text)
    return "".join(part if index % 2 else MARKDOWN.sub("", part) for index, part in enumerate(parts)).strip()
