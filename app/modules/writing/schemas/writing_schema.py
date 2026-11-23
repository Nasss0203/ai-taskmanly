from enum import Enum

from pydantic import AliasChoices, BaseModel, Field, model_validator

from app.shared.request_limits import WritingText


class WritingAction(str, Enum):
    IMPROVE = "IMPROVE"
    SHORTEN = "SHORTEN"
    EXPAND = "EXPAND"
    SUMMARIZE = "SUMMARIZE"
    TRANSLATE = "TRANSLATE"
    CONTINUE = "CONTINUE"
    DRAFT = "DRAFT"


class WritingRequest(BaseModel):
    action: WritingAction
    text: WritingText
    language: str | None = Field(
        default=None,
        max_length=100,
        validation_alias=AliasChoices("language", "targetLanguage"),
    )

    @model_validator(mode="after")
    def validate_translation_language(self) -> "WritingRequest":
        if self.action is WritingAction.TRANSLATE and (not self.language or not self.language.strip()):
            raise ValueError("language is required for TRANSLATE.")
        return self


class WritingUsage(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class WritingResponse(BaseModel):
    result: str
    provider: str
    model: str
    usage: WritingUsage | None = None
