from typing import Literal
from backend.app.shared.schema import CamelModel


class SetPublication(CamelModel):
    publication_state: Literal["published", "hidden"]
