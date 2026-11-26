from pydantic import Field, field_validator
from backend.app.shared.schema import CamelModel


class CreatePoint(CamelModel):
    name: str = Field(min_length=1, max_length=200)
    public_address: str = Field(min_length=1, max_length=500)
    directions: str | None = Field(default=None, max_length=2000)

    @field_validator("name", "public_address")
    @classmethod
    def required_text(cls, value):
        if not value.strip():
            raise ValueError("Text cannot be empty.")
        return value.strip()


class AssignStaff(CamelModel):
    user_email: str = Field(
        min_length=3, max_length=256, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$"
    )
    can_receive: bool
    can_return: bool
