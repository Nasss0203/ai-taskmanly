from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.shared.request_limits import Instruction


class GeneralQuestionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    question: Instruction
    now: AwareDatetime


class GeneralQuestionResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')

    answer: str = Field(min_length=1)
    usedModel: bool
    provider: str
    model: str
