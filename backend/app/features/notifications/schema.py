from typing import Annotated
from uuid import UUID
from pydantic import Field
from backend.app.shared.schema import CamelModel


class ReadCursors(CamelModel):
    read_after: dict[
        UUID, Annotated[int, Field(strict=True, ge=0, le=9223372036854775807)]
    ] = Field(default_factory=dict, max_length=1000)
