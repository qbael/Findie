from uuid import UUID
from pydantic import Field, field_validator
from backend.app.shared.schema import CamelModel


class SendMessage(CamelModel):
    client_message_id: UUID
    body: str = Field(min_length=1, max_length=4000)

    @field_validator("client_message_id")
    @classmethod
    def nonempty_uuid(cls, value):
        if value.int == 0:
            raise ValueError("ClientMessageId must be nonempty.")
        return value

    @field_validator("body")
    @classmethod
    def body_text(cls, value):
        if not value.strip():
            raise ValueError("Message cannot be empty.")
        return value.strip()
