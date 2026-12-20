from fastapi import APIRouter, Depends

from app.api.dependencies import get_general_question_service
from app.modules.general_question.schemas.general_question_schema import (
    GeneralQuestionRequest,
    GeneralQuestionResponse,
)
from app.modules.general_question.services.general_question_service import GeneralQuestionService

router = APIRouter()


@router.post('', response_model=GeneralQuestionResponse)
async def answer_general_question(
    request: GeneralQuestionRequest,
    service: GeneralQuestionService = Depends(get_general_question_service),
) -> GeneralQuestionResponse:
    return await service.process(request)
