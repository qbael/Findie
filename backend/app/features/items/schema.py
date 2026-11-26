from datetime import date
from typing import Literal
from uuid import UUID
from pydantic import AwareDatetime, Field
from backend.app.shared.schema import CamelModel


class ItemFilter(CamelModel):
    q: str | None = Field(None, max_length=200)
    area: str | None = Field(None, max_length=200)
    from_date: date | None = Field(None, alias="from")
    until: date | None = None
    point_id: UUID | None = None
    scope: Literal["public", "mine", "managed"] = "public"
    page: int = Field(1, ge=1, le=10000)
    page_size: int = Field(20, ge=1, le=100)


class CustodyInput(CamelModel):
    kind: Literal["person", "point", "external"]
    point_id: UUID | None = None
    name: str | None = Field(None, max_length=200)
    address: str | None = Field(None, max_length=500)
    instructions: str | None = Field(None, max_length=2000)
    confirmed_physical_receipt: bool = False


class ItemInput(CamelModel):
    title: str = Field(min_length=1, max_length=200)
    public_description: str = Field(min_length=1, max_length=5000)
    found_area: str = Field(min_length=1, max_length=200)
    found_time_precision: Literal["unknown", "date", "exact", "range"]
    found_on: date | None = None
    found_from: AwareDatetime | None = None
    found_until: AwareDatetime | None = None
    found_timezone: str = Field("Asia/Ho_Chi_Minh", min_length=1, max_length=100)
    verification_questions: list[str] | None = None


class CreateItemRequest(CamelModel):
    content: ItemInput
    custody: CustodyInput


class UpdateItemRequest(CamelModel):
    row_version: int = Field(ge=1)
    content: ItemInput


class DeleteItemRequest(CamelModel):
    row_version: int = Field(ge=1)


class PublicationRequest(CamelModel):
    row_version: int = Field(ge=1)
    state: Literal["published", "hidden"]
