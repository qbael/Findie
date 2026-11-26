"""Direct inference/search orchestration, independent of a broker or cache service."""

import asyncio
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from backend.app.features.images import privacy
from backend.app.features.search.store import Store
from backend.app.infrastructure.inference.ollama import Ollama, ModelUnavailable
from backend.app.infrastructure.storage import ProcessedStorage, secret
from backend.app.infrastructure.jobs import Jobs
from backend.app.shared.errors import ApiError


class AIEngine:
    def __init__(self, settings):
        self.settings = settings
        self.ollama = Ollama(settings)
        self.store = Store(
            secret(settings.search_database_url).replace(
                "postgresql+psycopg://", "postgresql://", 1
            ),
            settings.model_id,
            settings.revision,
            settings.dimensions,
            semantic_weight=settings.semantic_weight,
        )
        self.capacity = asyncio.Semaphore(1)

    @property
    def ready(self):
        return bool(self.settings.revision)

    async def probe(self):
        if not self.ready:
            return False
        try:
            async with asyncio.timeout(12):
                await self.store.check()
                await self.ollama.verify_models()
            return True
        except Exception:
            return False

    async def original_embedding(self, body, mime, *, ocr=True):
        clean = await privacy.normalize(body, mime)
        if not self.settings.image_search_enabled:
            return None
        async with self.capacity:
            value = await self.ollama.read_text(clean) if ocr else None
            vector = await self.ollama.embed_image(clean)
        result = {
            "modelId": self.settings.model_id,
            "modelRevision": self.settings.revision,
            "dimensions": self.settings.dimensions,
            "sourceSha256": sha256(body).hexdigest(),
            "vector": vector,
        }
        if value is not None:
            result["ocr"] = value | {
                "modelId": self.settings.redaction_model,
                "modelRevision": self.settings.redaction_revision,
                "processingProfile": "ocr-v1",
            }
        return result

    async def redact(self, body, mime):
        if not self.settings.redaction_revision:
            raise ApiError(
                503,
                "AI redaction model revision is not configured; no image was stored.",
            )
        async with self.capacity:
            return await privacy.redact(self.ollama, body, mime)

    async def close(self):
        await self.ollama.close()
        await self.store.close()


async def init_ai(app):
    app.state.ai = AIEngine(app.state.settings)
    app.state.storage = ProcessedStorage(app.state.settings)
    app.state.jobs = Jobs()


async def close_ai(app):
    await app.state.jobs.close()
    await app.state.ai.close()
