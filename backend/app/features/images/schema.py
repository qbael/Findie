from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class ReviewImageRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")
    content_version: int = Field(alias="contentVersion", ge=1)
    decision: Literal["approved", "rejected"]


class RetireImageRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")
    content_version: int = Field(alias="contentVersion", ge=1)
