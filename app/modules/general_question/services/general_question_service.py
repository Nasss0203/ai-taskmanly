import logging
from time import perf_counter

from app.core.exceptions import InvalidLLMResponseError
from app.llm.base import LLMProvider, answered_by
from app.modules.general_question.prompts.general_question_prompt import build_general_question_prompt
from app.modules.general_question.schemas.general_question_schema import GeneralQuestionRequest, GeneralQuestionResponse
from app.modules.general_question.services.general_question_rules import (
    asks_live_data,
    asks_now,
    is_english,
    live_data_answer,
    now_answer,
)
from app.modules.general_question.services.guide_topics import guide_answer, guide_topic
from app.shared.plain_answer import plain_answer
from app.shared.truncated_answer import complete_part, with_shortened_note

logger = logging.getLogger(__name__)

MAX_NEW_TOKENS = 600
RULES_PROVIDER = 'deterministic'
RULES_MODEL = 'general-question-rules-v1'


class GeneralQuestionService:
    def __init__(self, llm_provider: LLMProvider) -> None:
        self.llm_provider = llm_provider

    async def process(self, request: GeneralQuestionRequest) -> GeneralQuestionResponse:
        if asks_now(request.question):
            return self._rules_answer(now_answer(request.question, request.now))
        if asks_live_data(request.question):
            return self._rules_answer(live_data_answer(request.question))
        topic = guide_topic(request.question)
        if topic is not None:
            return self._rules_answer(guide_answer(topic, is_english(request.question)))
        started_at = perf_counter()
        system_prompt, user_prompt = build_general_question_prompt(
            request.question, request.now, request.history)
        for attempt in range(2):
            generation = await self.llm_provider.generate(
                system_prompt=system_prompt, user_prompt=user_prompt, max_new_tokens=MAX_NEW_TOKENS,
            )
            text = plain_answer(generation.text)
            answer = complete_part(text) if generation.truncated else text
            if answer:
                if generation.truncated:
                    answer = with_shortened_note(answer, is_english(request.question))
                provider_name, model_name = answered_by(generation, self.llm_provider)
                logger.info('general_question_answered provider=%s model=%s latency_ms=%.2f attempt=%d',
                            provider_name, model_name, (perf_counter() - started_at) * 1000, attempt + 1)
                return GeneralQuestionResponse(answer=answer, usedModel=True, provider=provider_name, model=model_name)
            logger.warning('general_question_empty attempt=%d', attempt + 1)
        raise InvalidLLMResponseError('General question answer is empty.')

    @staticmethod
    def _rules_answer(answer: str) -> GeneralQuestionResponse:
        return GeneralQuestionResponse(answer=answer, usedModel=False, provider=RULES_PROVIDER, model=RULES_MODEL)
