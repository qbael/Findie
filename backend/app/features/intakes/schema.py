from typing import Literal
from uuid import UUID
from pydantic import Field
from backend.app.shared.schema import CamelModel


class CreateIntakeRequest(CamelModel):
    target_point_id: UUID
    row_version: int = Field(ge=1)


class IntakeDecisionRequest(CamelModel):
    decision: Literal["received", "rejected"]
    row_version: int = Field(ge=1)
    confirmed_physical_receipt: bool = False
    note: str | None = Field(None, max_length=2000)
