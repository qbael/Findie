from uuid import UUID
from pydantic import Field
from backend.app.shared.schema import CamelModel


class ReturnItemRequest(CamelModel):
    row_version: int = Field(ge=1)
    confirmed_physical_handover: bool
    claim_id: UUID | None = None
    recipient_user_id: UUID | None = None
    verification_note: str | None = Field(None, max_length=2000)
