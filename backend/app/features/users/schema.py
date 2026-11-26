from pydantic import Field, field_validator
from backend.app.shared.schema import CamelModel


class UpdateUser(CamelModel):
    display_name: str = Field(min_length=1, max_length=120)

    @field_validator("display_name")
    @classmethod
    def trim_name(cls, value):
        if not value.strip():
            raise ValueError("Display name cannot be empty.")
        return value.strip()
