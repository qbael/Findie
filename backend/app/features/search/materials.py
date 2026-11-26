from dataclasses import dataclass, field
from io import BytesIO
from PIL import Image
from backend.app.features.images import privacy


@dataclass
class Material:
    item_id: str
    status: str
    text: str = field(default="", repr=False)
    image: bytes | None = field(default=None, repr=False)
    source: dict | None = None


def sources(candidate):
    return candidate.get("sources") or [
        {
            key: candidate[key]
            for key in (
                "documentVersion",
                "sourceId",
                "sourceKind",
                "sourceVersion",
                "sourceSha256",
            )
        }
    ]


def thumbnail(body, mime):
    with Image.fromarray(privacy._decode(body, mime)) as image:
        image.thumbnail((512, 512), Image.Resampling.LANCZOS)
        result = BytesIO()
        image.save(result, format="JPEG", quality=85)
        return result.getvalue()
