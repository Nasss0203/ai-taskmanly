import json
import re
from functools import cache
from pathlib import Path
from typing import Any

from app.modules.general_question.services.general_question_rules import fold

GUIDE_FILE = Path(__file__).parents[1] / 'guide_topics.json'

ASK_LEAD = re.compile(
    r'^(?:(?:cho (?:toi|minh|em) hoi|(?:toi|minh|em) (?:muon|can) (?:biet|hoi)|ban oi|xin hoi|giup (?:toi|minh) biet|'
    r'(?:hay )?chi (?:cho )?(?:toi|minh|em)|trong taskmanly|in taskmanly|please tell me|tell me|show me)\s*[,:]?\s*)*'
    r'(?:(?:toi|minh|em) (?:phai )?)?'
    r'(?:lam sao|lam the nao|lam cach nao|cach|co cach nao|huong dan|(?<=toi )co the|(?<=minh )co the|(?<=em )co the|how (?:do|can|to|would|should)|'
    r'where (?:do|can|is|are)|can i|could i|is it possible|is there (?:a|any) way|what is the way)\b'
)
ASK_TAIL = re.compile(
    r'\b(?:lam sao|the nao|nhu nao|kieu gi|cach nao|o dau|cho nao)\s*[?.!]*$'
)
ASK_ABLE = re.compile(r'^(?!(?:tao|them|xoa|lap|danh dau|create|delete|remove)\b).*\bduoc (?:khong|ko|k|chu)\s*[?.!]*$')
ASK_APP = re.compile(r'\b(?:taskmanly|ung dung|app)\b.*\bco\b.*\bkhong\s*[?.!]*$|\bdoes taskmanly\b')
COMMAND_LEAD = re.compile(
    r'^(?:viet|soan|dich|tom tat|sua|chen|thay|write|draft|translate|summari[sz]e|insert|'
    r'(?:them|add)\s+(?:(?:mot|1|a|an)\s+)?(?:to-?do|viec|muc|cau|doan|chu|heading|tieu de))\b'
)
POLITE_COMMAND = re.compile(r'\b(?:giup|ho|ban co the|can you|could you)\b')
OTHER_PRODUCT = re.compile(
    r'\b(?:sql|postgres\w*|mysql|mongodb|python|pandas|java|javascript|typescript|react|nextjs|next\.js|nestjs|html|css|'
    r'wordpress|notion|trello|jira|slack|github|facebook|youtube|google|figma|canva|powerpoint|'
    r'pdf|docx|word|html|json|png)\b|\b(?:trong|tren|bang|in|with|using) (?:excel|zalo|messenger)\b'
)
NOT_COVERED = re.compile(
    r'\b(?:xoa|go|tat|sua|huy|roi khoi|gioi han|delete|remove|edit|turn off|disable|cancel|leave|limit)\b'
)

PAGE = r'(?:(?:mot|1|cai|a|an|the|my|this|new|deleted|nhung|cac)\s+)*(?:trang|pages?)\b'
PEOPLE = (r'(?:nguoi (?:khac|dung|vao|moi)|thanh vien|dong nghiep|ban be|'
          r'(?:new )?(?:people|members?|someone|teammates?|users?|colleagues?))')
PASSWORD_TAIL = (
    r'(?:\s+(?:tai khoan|dang nhap|cua (?:toi|minh|em)|moi|cu|nay|day|thi|phai|trong|tren|o|cho|taskmanly|app|ung dung|'
    r'(?:bang|qua|via|by|with) email|lam sao|lam the nao|(?:nhu )?the nao|nhu nao|kieu gi|cach nao|o dau|cho nao|'
    r'(?:duoc )?(?:khong|ko|k|chu)|my|the|account|in|on|for|of|here))*\s*[?.!]*$'
)
TOPIC_PATTERNS = {
    'createPage': (
        rf'\b(?:tao|them|create|make|add) (?:(?:mot|1|moi) )*{PAGE}(?! (?:con|web|chu)\b)'
        r'|\b(?:tao|them|create|make|add) .*\b(?:to-?do|viec can lam|checklist)\b'
    ),
    'createDatabase': (
        r'\b(?:tao|them|create|add|make|insert) (?:(?:mot|1|cai|a|an|new) )*'
        r'(?:database|table|co so du lieu|bang(?! (?:ai|template|mau|cach|tay)\b))\b'
        r'|\b(?:tao|them|add|create) (?:(?:mot|1|a|an|new) )*(?:cot|property|properties|thuoc tinh|columns?|hang|dong|rows?)\b'
    ),
    'changePassword': (
        r'\b(?:doi|dat|thay|thay doi|cap nhat|lay lai|khoi phuc|quen) (?:lai )?(?:mat khau|password|mk|pass)\b' + PASSWORD_TAIL
        + r'|\b(?:change|reset|set|update|forgot|forget|recover) (?:(?:my|the|a|new|account|taskmanly) )*password\b' + PASSWORD_TAIL
    ),
    'inviteWorkspace': (
        rf'(?<!cho )(?<!voi )\bmoi (?:them )?{PEOPLE}|\bmoi\b.* vao (?:workspace|khong gian)'
        rf'|\binvite (?:(?:a|an|my|other) )*{PEOPLE}|\b(?:invite|add|them)\b.*\b(?:to|into|in|vao) (?:the |my |a )?workspace\b'
    ),
    'teamspace': r'\b(?:tao|lap|moi|them|create|make|add|invite)\b.*\bteamspaces?\b',
    'sharePage': (
        rf'\bchia se (?:(?:mot|1) )?(?:trang|page|link|cho)\b|\bshare {PAGE}'
        r'|\b(?:sao chep|copy|lay|get)\b.*\blink\b|\bphan quyen (?:trang|page)\b'
    ),
    'comment': (
        r'\b(?:binh luan|comments?)\b|\b(?:nhac ten|nhac den|tag|mention) (?:mot |a |an |another )?'
        r'(?:ai|nguoi|thanh vien|dong nghiep|someone|people|person|member)\b'
    ),
    'inbox': (
        r'\b(?:hop thu|inbox)\b|\bxem\b.*\bthong bao\b|\bthong bao\b.* (?:o dau|cho nao)'
        r'|\b(?:check|see|view|find|read|where)\b.*\bnotifications?\b'
    ),
    'activity': (
        r'\blich su (?:hoat dong|chinh sua|thay doi|sua)\b|\b(?:nhat ky|xem) hoat dong\b'
        rf'|\bai (?:da |vua )?(?:sua|thay doi|chinh sua) (?:trang|page)|\bactivity\b|\bwho (?:changed|edited) {PAGE}|\bedit history\b'
    ),
    'databaseViews': (
        r'\b(?:doi|them|chuyen|tao|switch|add|change|create)\b.*\b(?:views?|che do xem|kieu xem)\b'
        r'|\b(?:loc|sap xep|filter|sort)\b.*\b(?:bang|database|du lieu|hang|dong|view|table|rows?|data)\b'
        r'|\b(?:dang|che do) (?:lich|board|kanban)\b|\b(?:board|calendar|kanban) view\b'
    ),
    'subtasks': r'\bviec con\b|\bsub-?\s?tasks?\b|\bchia nho (?:cong )?viec\b',
    'importExport': (
        r'(?<!ban )(?<!dang )\b(?:nhap|xuat(?! ban\b)|import|export)\b.*'
        r'\b(?:csv|excel|xlsx|markdown|du lieu|database|bang|trang|pages?|data|tables?|files?)\b'
    ),
    'template': (
        r'\b(?:dung|su dung|ap dung|use|apply) (?:(?:mot|1|a|an|the) )?templates?\b'
        rf'|\b(?:tao|create|make) {PAGE}.*\b(?:tu|bang|theo|from|using|with) (?:(?:mot|a|an|the) )?templates?\b'
    ),
    'favorites': r'\byeu thich\b|\bfavou?rites?\b|\bdanh dau sao\b|\bstar (?:a|the|my) page\b',
    'trash': (
        rf'\b(?:khoi phuc|phuc hoi|lay lai|restore|recover|undelete)\b.*\b(?:trang|pages?)\b'
        rf'|\b(?:trang|page)\b.*\b(?:khoi phuc|phuc hoi|lay lai|restore|recover)\b'
        rf'|\b(?:xoa|delete|remove) (?:nham )?{PAGE}|\bthung rac\b|\btrash\b'
    ),
    'lockPage': rf'\bkhoa (?:(?:mot|1|cai) )?(?:trang|page)\b(?! hoc)|\b(?:un)?lock {PAGE}|\bsua nham\b',
    'publishSite': rf'\bxuat ban (?:(?:mot|1) )?(?:trang|page|site|web)\b|\bcong khai (?:trang|page)\b|\b(?:un)?publish {PAGE}',
    'askAi': (
        rf'\b(?:tao|create|make) {PAGE}.*\b(?:bang|voi|with|using|by) (?:the )?ai\b'
        rf'|\b(?:nho|dung|hoi|ask|use) (?:the )?ai\b.*\b(?:tao|create|make) {PAGE}'
    ),
    'createTemplate': (
        r'\b(?:tao|lam) (?:(?:mot|1) )?template\b|\b(?:create|make) (?:(?:a|an|my|new|own) )*templates?\b'
        r'|\b(?:luu|save)\b.*\btemplate\b'
    ),
    'publishTemplate': (
        r'\b(?:dua|dang|xuat ban|phat hanh|niem yet|ban|publish|list|sell|release) (?:(?:mot|1|a|an|my|the) )*templates?\b'
        r'|\btemplates?\b.*\b(?:len|on|to) (?:the )?marketplace\b'
    ),
    'creatorProfile': (
        r'\b(?:ho so|profile)\b.*\b(?:creator|nha sang tao)\b|\bcreator profile\b'
        r'|\b(?:doanh thu|thu nhap|luot xem|luot dung|luot mua|so lieu|earnings|views|purchases|analytics)\b.*\btemplates?\b'
        r'|\btemplates?\b.*\b(?:earnings|analytics)\b'
    ),
}
TOPICS = {topic: re.compile(pattern) for topic, pattern in TOPIC_PATTERNS.items()}
COVERS_REMOVAL = {'trash', 'favorites', 'lockPage', 'publishSite', 'activity'}
MORE_SPECIFIC = {
    'createPage': {'askAi', 'template', 'createTemplate', 'createDatabase', 'favorites'},
    'createTemplate': {'publishTemplate', 'template'},
    'trash': {'favorites'},
    'createDatabase': {'databaseViews', 'subtasks'},
    'inviteWorkspace': {'teamspace'},
}


@cache
def guide_texts() -> dict[str, dict[str, Any]]:
    return json.loads(GUIDE_FILE.read_text(encoding='utf-8'))


def asks_how_to(text: str) -> bool:
    if COMMAND_LEAD.match(text) or re.search(r'["“”:]', text):
        return False
    if ASK_LEAD.match(text):
        return True
    return bool(ASK_TAIL.search(text) or ASK_ABLE.search(text) or ASK_APP.search(text)) and not POLITE_COMMAND.search(text)


def guide_topic(question: str) -> str | None:
    text = fold(question)
    if not asks_how_to(text) or OTHER_PRODUCT.search(text):
        return None
    found = {topic for topic, pattern in TOPICS.items() if pattern.search(text)}
    if NOT_COVERED.search(text):
        found &= COVERS_REMOVAL
    found -= {topic for topic in found if MORE_SPECIFIC.get(topic, set()) & found}
    return found.pop() if len(found) == 1 else None


def guide_answer(topic: str, english: bool) -> str:
    text = guide_texts()['en' if english else 'vi'][topic]
    steps = '\n'.join(f'{number}. {step}' for number, step in enumerate(text['steps'], 1))
    return f"{text['title']}\n{steps}"
