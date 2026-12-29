import asyncio

import pytest

from app.modules.general_question.services.general_question_rules import is_english
from app.modules.general_question.services.guide_topics import TOPICS, guide_answer, guide_texts, guide_topic
from app.modules.intent.schemas.intent_schema import IntentRequest
from app.modules.intent.services.intent_service import IntentService
from tests.fakes.fake_async_llm_provider import FakeLLMProvider

QUESTIONS = {
    'createPage': ['Làm sao để tạo trang mới?', 'cách thêm to-do vào trang?', 'How do I create a page?'],
    'createDatabase': ['Làm sao tạo database?', 'thêm cột vào bảng thế nào?', 'How to create a table on a page'],
    'changePassword': [
        'Làm sao đổi mật khẩu?', 'cách đổi mật khẩu tài khoản', 'Quên mật khẩu thì làm sao?', 'Đặt lại mật khẩu qua email thế nào?',
        'Tôi có thể đổi mật khẩu không?', 'đổi mk ở đâu', 'How do I change my password?', 'How can I reset my password in Taskmanly?',
    ],
    'inviteWorkspace': ['làm sao để mời người khác vào workspace?', 'Cách mời thành viên', 'How do I invite people?'],
    'teamspace': ['Làm sao tạo teamspace?', 'Mời thành viên vào teamspace thế nào?', 'How can I create a teamspace?'],
    'sharePage': ['Làm sao chia sẻ trang cho người khác?', 'Tôi có thể chia sẻ page không?', 'how do I share a page?'],
    'comment': ['Làm sao để bình luận?', 'Cách nhắc tên người khác', 'How do I comment on a block?'],
    'inbox': ['Xem thông báo ở đâu?', 'Hộp thư ở chỗ nào?', 'Where can I see notifications?'],
    'activity': ['Xem lịch sử chỉnh sửa ở đâu?', 'Làm sao biết ai đã sửa trang?', 'How do I see who edited a page?'],
    'databaseViews': ['Làm sao lọc dữ liệu trong bảng?', 'Cách đổi view', 'How do I sort a table?'],
    'subtasks': ['Làm sao thêm việc con?', 'Chia nhỏ công việc thế nào?', 'How do I add a sub-task?'],
    'importExport': ['Làm sao xuất bảng ra Excel?', 'Nhập file CSV được không?', 'Can I export a page to Markdown?'],
    'template': ['Làm sao dùng template?', 'Tạo trang từ template thế nào?', 'How do I use a template?'],
    'favorites': ['Làm sao thêm trang vào yêu thích?', 'Xoá trang khỏi yêu thích thế nào?', 'How do I add a page to favorites?'],
    'trash': ['Tôi xoá nhầm trang thì khôi phục được không?', 'Thùng rác ở đâu?', 'Can I restore a deleted page?'],
    'lockPage': ['Làm sao khoá trang?', 'Khóa page được không?', 'How do I lock a page?'],
    'publishSite': ['Làm sao xuất bản trang?', 'Công khai trang thế nào?', 'How do I publish a page?'],
    'askAi': ['Tạo trang mới bằng AI thế nào?', 'Làm sao nhờ AI tạo trang?', 'How do I create a page with AI?'],
    'createTemplate': ['Làm sao tạo template?', 'Lưu trang thành template thế nào?', 'How do I create a template?'],
    'publishTemplate': ['Làm sao đưa template lên marketplace?', 'Cách bán template', 'How do I sell a template?'],
    'creatorProfile': ['Làm sao tạo hồ sơ creator?', 'Xem doanh thu template ở đâu?', 'Where can I see template analytics?'],
}
NOT_GUIDE = [
    'xoá trang A', 'tạo trang kế hoạch tuần', 'thêm to-do vào trang A', 'bạn có thể khoá trang A giúp tôi được không?',
    'tạo trang kế hoạch tuần được không?', 'có thể tạo trang kế hoạch tuần không?', 'xoá trang A được không?',
    'can you create a page about travel', 'tạo trang hướng dẫn mời thành viên', 'viết hướng dẫn xuất Excel',
    'thêm to-do hỏi sếp xuất Excel được không', 'thêm to-do "chia sẻ trang thế nào?" vào trang A',
    'trang Hội họp tuần còn việc nào chưa xong?', 'tóm tắt trang Khoá học', 'trang này nói gì về template?',
    'Làm sao tạo bảng trong PostgreSQL?', 'Cách lọc dữ liệu trong Excel', 'How do I create a page in WordPress?',
    'Làm sao xuất bảng ra PDF?', 'Làm sao đăng nhập lại?', 'Làm sao xoá teamspace?',
    'Làm sao đổi mật khẩu wifi?', 'Cách đổi mật khẩu Gmail', 'Làm sao đặt mật khẩu cho trang?', 'Quên mật khẩu Zalo thì làm sao?',
    'How do I change my wifi password?', 'How do I reset my Facebook password?', 'thêm to-do đổi mật khẩu vào trang A',
    'Làm sao xoá thành viên khỏi workspace?', 'Làm sao xoá database?', 'Taskmanly có gọi video không?',
    'So sánh AWS EC2 và Lambda', 'NestJS là gì?', 'Làm sao học tiếng Anh hiệu quả?', 'template là gì?',
    'Cách nói chuyện với mọi người', 'khoá học nào tốt?',
]


def classify(sentence: str, answer: str | None = None, **context: object) -> str:
    provider = FakeLLMProvider([answer] if answer else [])
    request = IntentRequest(instruction=sentence, **context)
    return asyncio.run(IntentService(provider).process(request)).result.intent


def test_every_topic_has_text_and_a_pattern_in_both_languages() -> None:
    texts = guide_texts()
    assert set(texts['vi']) == set(texts['en']) == set(TOPICS) == set(QUESTIONS)
    assert all(topic['title'] and topic['steps'] for language in texts.values() for topic in language.values())


@pytest.mark.parametrize(('question', 'topic'), [(q, topic) for topic, group in QUESTIONS.items() for q in group])
def test_how_to_question_finds_its_topic(question: str, topic: str) -> None:
    assert guide_topic(question) == topic


@pytest.mark.parametrize('question', [q for group in QUESTIONS.values() for q in group])
def test_how_to_question_is_answered_without_a_page(question: str) -> None:
    assert classify(question) == 'GENERAL_QUESTION'


@pytest.mark.parametrize('sentence', NOT_GUIDE)
def test_other_sentences_do_not_match_the_guide(sentence: str) -> None:
    assert guide_topic(sentence) is None


@pytest.mark.parametrize(('sentence', 'intent'), [
    ('xoá trang A', 'MODIFY_PAGE'),
    ('tạo trang kế hoạch tuần', 'CREATE_PAGE'),
    ('trang Hội họp tuần còn việc nào chưa xong?', 'PAGE_QUESTION'),
])
def test_commands_and_page_questions_keep_their_intent(sentence: str, intent: str) -> None:
    assert classify(sentence) == intent


def test_selected_text_is_not_a_guide_question() -> None:
    model = '{"intent":"OTHER","writingAction":null,"language":null}'
    assert classify('Làm sao khoá trang?', model, selectedText='Một đoạn chữ') == 'OTHER'


def test_guide_answer_keeps_the_steps_as_written() -> None:
    assert guide_answer('trash', english=False) == (
        'Xoá và khôi phục page\n'
        '1. Bấm dấu … của page và chọn "Chuyển vào thùng rác".\n'
        '2. Bấm "Thùng rác" ở sidebar và tìm page cần lấy lại.\n'
        '3. Bấm "Khôi phục" ở page đó.'
    )


@pytest.mark.parametrize(('question', 'english'), [
    ('Can I restore a deleted page?', True), ('How do I lock a page?', True),
    ('lam the nao de khoa trang', False), ('Làm sao khoá trang?', False),
])
def test_answer_language_follows_the_question(question: str, english: bool) -> None:
    assert is_english(question) is english
