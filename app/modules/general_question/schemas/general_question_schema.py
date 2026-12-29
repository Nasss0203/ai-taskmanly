from typing import Annotated

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field

from app.shared.request_limits import Instruction, require_non_blank

MAX_HISTORY_TURNS = 2


class GeneralQuestionTurn(BaseModel):
    model_config = ConfigDict(extra='forbid')

    question: Annotated[str, Field(min_length=1, max_length=500), AfterValidator(require_non_blank)]
    answer: Annotated[str, Field(min_length=1, max_length=1500), AfterValidator(require_non_blank)]

class GeneralQuestionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    question: Instruction
    now: AwareDatetime
    history: list[GeneralQuestionTurn] = Field(default_factory=list, max_length=MAX_HISTORY_TURNS)


class GeneralQuestionResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')

    answer: str = Field(min_length=1)
    usedModel: bool
    provider: str
    model: str
