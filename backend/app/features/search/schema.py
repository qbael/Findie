from datetime import date, datetime, timezone
from pydantic import BaseModel, ConfigDict, Field, model_validator


class SearchFilter(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")
    area: str | None = Field(default=None, max_length=200)
    from_: date | None = Field(default=None, alias="from")
    until: date | None = None
    limit: int = Field(default=10, ge=1, le=10)
    lost_at: datetime | None = Field(default=None, alias="lostAt")

    @model_validator(mode="after")
    def valid(self):
        if (
            self.from_
            and self.until
            and self.from_ > self.until
            or self.from_ == date.min
            or self.until == date.max
        ):
            raise ValueError("Invalid date filter.")
        if self.lost_at and (
            self.lost_at.tzinfo is None or self.lost_at > datetime.now(timezone.utc)
        ):
            raise ValueError("Lost time must be a past timestamp with timezone offset.")
        self.area = self.area.strip() or None if self.area else None
        return self


class SearchRequest(SearchFilter):
    text: str = Field(min_length=1, max_length=2000)

    @model_validator(mode="after")
    def text_valid(self):
        self.text = self.text.strip()
        if not self.text:
            raise ValueError("Enter a search description.")
        return self


def parse_filter(request):
    from pydantic import ValidationError
    from backend.app.shared.errors import ApiError

    try:
        return SearchFilter.model_validate(dict(request.query_params))
    except ValidationError:
        raise ApiError(400, "Invalid search filters.") from None
