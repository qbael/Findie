from typing import Literal
from pydantic import Field
from backend.app.shared.schema import CamelModel


class ClaimAnswerInput(CamelModel):
    slot: int = Field(ge=1, le=3)
    answer_text: str | None = Field(None, max_length=2000)


class CreateClaimRequest(CamelModel):
    content_version: int = Field(ge=1)
    answers: list[ClaimAnswerInput] | None = None


class DecisionRequest(CamelModel):
    decision: Literal["approved", "rejected"]
    note: str | None = Field(None, max_length=2000)
