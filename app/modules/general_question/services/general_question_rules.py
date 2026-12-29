import re
import unicodedata
from datetime import datetime, timedelta, timezone

VIETNAM_TIME = timezone(timedelta(hours=7))
VI_WEEKDAYS = ('Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy', 'Chủ nhật')
EN_WEEKDAYS = ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')

LIVE_DATA_ANSWER_VI = (
    'AI không tra cứu được thông tin thời gian thực như thời tiết, tin tức, giá cả hay tỉ giá. '
    'Bạn hãy xem ở nguồn chính thức.'
)
LIVE_DATA_ANSWER_EN = (
    'AI cannot look up real-time information such as weather, news, prices or exchange rates. '
    'Please check an official source.'
)

ASKS_NOW = re.compile(
    r'\b(?:hom nay|bay gio|hien tai|luc nay|hom ni)\b.*'
    r'\b(?:thu may|thu gi|thu bao nhieu|ngay may|ngay bao nhieu|ngay gi|ngay nao|thang may|nam may|may gio|'
    r'bao nhieu gio)\b'
    r'|^(?:may gio roi|bay gio la may gio|hom nay ngay may|hom nay thu may)\b'
    r"|\bwhat(?: is|'s)? (?:the )?(?:time|date|day)\b|\bwhat day is (?:it|today)\b|\btoday'?s date\b"
    r'|\bwhat time is it\b'
)
ASKS_LIVE_DATA = re.compile(
    r'\b(?:thoi tiet|du bao thoi tiet|weather|forecast|tin tuc|ban tin|thoi su|news|headlines?|'
    r'gia vang|gia xang|gia dau|ti gia|ty gia|exchange rates?|stock prices?|bitcoin price|'
    r'gia (?:bitcoin|btc|co phieu|chung khoan|usd|do la|euro)|ket qua (?:xo so|bong da|tran dau)|ty so tran)\b'
)
DEFINES_LIVE_TERM = re.compile(
    r'^(?:thoi tiet|tin tuc|ban tin|thoi su|gia vang|gia xang|gia dau|ti gia|ty gia) '
    r'(?:co )?(?:nghia )?la gi\s*\??$'
)
UNACCENTED_VIETNAMESE = re.compile(r'\b(?:lam sao|lam the|the nao|cach|khong|duoc|trang|toi|minh|la gi)\b')
ASKS_GENERAL = re.compile(
    r'^(?:xin chao|chao|hello|hi|hey|cam on|thanks?|thank you|ban la ai|ban ten gi|who are you|'
    r'ban lam duoc gi|ban giup duoc gi|what can you do|cach dung|huong dan dung|lam sao|lam the nao|'
    r'tai sao|vi sao|so sanh|giai thich|the nao la|what|how|why|who|when|where|which|compare|tell me)\b'
    r'|\b(?:la gi|la ai|nghia la gi|co nghia la gi|la sao|o dau|khi nao|bao nhieu|nhu the nao|'
    r'tai sao|vi sao|the nao)\s*\??\s*$'
)


def fold(text: str) -> str:
    folded = unicodedata.normalize('NFD', text).casefold().replace('đ', 'd')
    folded = ''.join(char for char in folded if unicodedata.category(char) != 'Mn')
    return re.sub(r'\s+', ' ', folded).strip()


def asks_now(question: str) -> bool:
    return bool(ASKS_NOW.search(fold(question)))


def asks_live_data(question: str) -> bool:
    text = fold(question)
    return bool(ASKS_LIVE_DATA.search(text)) and not DEFINES_LIVE_TERM.match(text)


def asks_general(question: str) -> bool:
    return bool(ASKS_GENERAL.search(fold(question)))


def is_english(question: str) -> bool:
    if fold(question) != re.sub(r'\s+', ' ', question.casefold()).strip() or UNACCENTED_VIETNAMESE.search(fold(question)):
        return False
    return bool(re.search(r'\b(?:what|how|why|who|when|where|which|is|are|the|today|time|date|day|weather|can i|do i|does)\b',
                          question.casefold()))


def now_answer(question: str, now: datetime) -> str:
    local = now.astimezone(VIETNAM_TIME)
    if is_english(question):
        return (f"Today is {EN_WEEKDAYS[local.weekday()]}, {local:%d/%m/%Y}. "
                f"The time is {local:%H:%M} (Vietnam time, UTC+7).")
    return (f"Hôm nay là {VI_WEEKDAYS[local.weekday()]}, ngày {local:%d/%m/%Y}. "
            f"Bây giờ là {local:%H:%M} (giờ Việt Nam, UTC+7).")


def live_data_answer(question: str) -> str:
    return LIVE_DATA_ANSWER_EN if is_english(question) else LIVE_DATA_ANSWER_VI


ASKS_ABOUT_APP = re.compile(
    r'\b(?:taskmanly|ung dung nay|app nay|phan mem nay|web nay|this (?:app|tool|site)|hoi ai|ask ai|'
    r'trang|pages?|workspaces?|teamspaces?|sidebar|thanh ben|blocks?|to-?dos?|bang|cot|database|template|mau|'
    r'tai khoan|account|mat khau|password|dang nhap|dang xuat|sign ?(?:in|out)|log ?(?:in|out)|avatar|anh dai dien|'
    r'anh bia|cover|thong bao|notifications?|thanh vien|members?|chia se|share|binh luan|comments?|export|import|'
    r'giao dien|dark mode|cai dat|settings?|thung rac|trash|nang cap|upgrade|goi (?:pro|free|plus|business)|'
    r'nut|menu|phim tat|shortcuts?|yeu thich|favou?rites?|khoa|xuat ban|publish|slack|google calendar)\b'
)


def asks_about_app(question: str) -> bool:
    return ASKS_ABOUT_APP.search(fold(question)) is not None
