import asyncio
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from backend.app.features.images import privacy
from backend.app.features.search.repo import SearchRepository
from backend.app.features.search.ranking import MAX_SEARCH_CANDIDATES, fuse_rankings
from backend.app.features.search.quality import select_candidates
from backend.app.features.search.reranker import rerank
from backend.app.features.search.materials import Material, thumbnail, sources
from backend.app.infrastructure.inference.ollama import ModelUnavailable
from backend.app.shared.recovery import RecoveryWorkflow
from backend.app.shared.errors import ApiError


class SearchService:
    def __init__(self, session, ai, storage):
        self.session = session
        self.ai = ai
        self.storage = storage
        self.repo = SearchRepository(session)
        self.workflow = RecoveryWorkflow(session)

    @staticmethod
    def matches(item, filter):
        if filter.from_:
            start = datetime.combine(
                filter.from_, datetime.min.time(), timezone(timedelta(hours=7))
            )
            if not (
                item.found_on
                and item.found_on >= filter.from_
                or (item.found_until or item.found_from)
                and (item.found_until or item.found_from) >= start
            ):
                return False
        if filter.until:
            end = datetime.combine(
                filter.until + timedelta(days=1),
                datetime.min.time(),
                timezone(timedelta(hours=7)),
            )
            if not (
                item.found_on
                and item.found_on <= filter.until
                or item.found_from
                and item.found_from < end
            ):
                return False
        return True

    @staticmethod
    def time_bonus(item, lost_at):
        if not lost_at:
            return 0
        if item.found_from and (item.found_until or item.found_from) >= lost_at:
            return (
                0.05
                * (1 if item.found_until is None else 0.5)
                * max(
                    0,
                    1 - max(0, (item.found_from - lost_at).total_seconds() / 3600) / 24,
                )
            )
        try:
            if (
                item.found_on
                == lost_at.astimezone(ZoneInfo(item.found_timezone)).date()
            ):
                return 0.02
        except ZoneInfoNotFoundError:
            pass
        return 0

    async def materials(self, candidates):
        items = await self.repo.items([value["itemId"] for value in candidates])
        result = {}
        for candidate in candidates:
            identifier = candidate["itemId"]
            item = items.get(identifier)
            if (
                not item
                or item.publication_state != "published"
                or item.lifecycle != "active"
                or not await self.repo.current_sources(item, candidate)
            ):
                result[identifier] = Material(identifier, "stale")
                continue
            images = await self.repo.public_images(item.id)
            if not images:
                result[identifier] = Material(identifier, "stale")
                continue
            image, obj = images[0]
            try:
                body = await self.storage.read(obj)
                small = await asyncio.to_thread(thumbnail, body, obj.content_type)
            except Exception:
                result[identifier] = Material(identifier, "unavailable")
                continue
            source = {
                "documentVersion": item.document_version,
                "sourceId": str(image.id),
                "sourceKind": "image",
                "sourceVersion": image.content_version,
                "sourceSha256": obj.sha256,
            }
            result[identifier] = Material(
                identifier,
                "ready",
                item.title + "\n" + item.public_description,
                small,
                source,
            )
        return result

    async def search(self, actor, filter, text=None, images=()):
        settings = self.ai.settings
        if not self.ai.ready:
            raise ApiError(
                503, "AI model revision is not configured; use basic item filters."
            )
        if images and not settings.image_search_enabled:
            raise ApiError(503, "Image search is not configured.")
        mode = "combined" if images and text else "image" if images else "text"
        rankings = []
        prepared = []
        query_images = []
        text_index = None
        preferred = set()
        try:
            async with asyncio.timeout(955 if images else 45):
                for body, mime in images:
                    normalized = await privacy.normalize(body, mime)
                    query_images.append(
                        await asyncio.to_thread(thumbnail, normalized, "image/png")
                    )
                    async with self.ai.capacity:
                        vector = await self.ai.ollama.embed_image(normalized)
                    args = (
                        "",
                        vector,
                        filter.area,
                        filter.from_,
                        filter.until,
                        MAX_SEARCH_CANDIDATES,
                    )
                    kwargs = {"modality": "image", "include_similarity": True}
                    ranking = await self.ai.store.search(*args, **kwargs)
                    rankings.append(ranking)
                    prepared.append((args, kwargs))
                    if filter.area:
                        preferred.update(hit["itemId"] for hit in ranking)
                if text:
                    text_index = len(rankings)
                    async with self.ai.capacity:
                        vector = await self.ai.ollama.embed(text, query=True)
                    args = (
                        text,
                        vector,
                        filter.area,
                        filter.from_,
                        filter.until,
                        MAX_SEARCH_CANDIDATES,
                    )
                    kwargs = {
                        "include_images": settings.image_search_enabled,
                        "include_similarity": True,
                    }
                    ranking = await self.ai.store.search(*args, **kwargs)
                    rankings.append(ranking)
                    prepared.append((args, kwargs))
                    if filter.area:
                        preferred.update(hit["itemId"] for hit in ranking)
                if filter.area and not any(
                    hit.get("similarity", -1)
                    >= (
                        settings.min_text_similarity
                        if index == text_index
                        else settings.min_image_similarity
                    )
                    for index, ranking in enumerate(rankings)
                    for hit in ranking
                ):
                    rankings = [
                        await self.ai.store.search(*args, **kwargs, outside_area=True)
                        for args, kwargs in prepared
                    ]
                    preferred.clear()
        except ValueError:
            raise ApiError(400, "Invalid search image or model input.") from None
        except Exception:
            raise ApiError(
                503, "AI search is unavailable; use basic item filters."
            ) from None
        candidates = fuse_rankings(
            rankings,
            text_index=text_index,
            weights=[
                0.5 if index == text_index and images else 1
                for index in range(len(rankings))
            ],
            preferred_ids=preferred,
        )
        scores = {}
        for index, ranking in enumerate(rankings):
            kind = "text" if index == text_index else "image"
            for hit in ranking:
                value = scores.setdefault(hit["itemId"], {"image": None, "text": None})
                if value[kind] is None or hit.get("similarity", -1) > value[kind]:
                    value[kind] = hit.get("similarity", -1)
        method = "similarity_fallback"
        minimum_image = settings.min_image_similarity
        minimum_text = settings.min_text_similarity
        if candidates and settings.reranker_revision:
            try:
                async with asyncio.timeout(15):
                    materials = await self.materials(candidates)
                    candidates = [
                        hit
                        for hit in candidates
                        if materials[hit["itemId"]].status != "stale"
                    ]
                    if any(
                        value.status == "unavailable" for value in materials.values()
                    ):
                        raise ModelUnavailable("materials_unavailable")
                    ready = {
                        key: value
                        for key, value in materials.items()
                        if value.status == "ready"
                    }
                    scores = (
                        await rerank(
                            self.ai.ollama,
                            settings,
                            ready,
                            text,
                            query_images,
                            datetime.now(timezone.utc) + timedelta(seconds=15),
                        )
                        if ready
                        else {}
                    )
                    candidates = [
                        hit
                        | {
                            "sources": list(sources(hit))
                            + (
                                [ready[hit["itemId"]].source]
                                if ready[hit["itemId"]].source not in sources(hit)
                                else []
                            )
                        }
                        for hit in candidates
                    ]
                    minimum_image = settings.rerank_min_image_score
                    minimum_text = settings.rerank_min_text_score
                    method = "reranker"
            except Exception:
                pass
        candidates = select_candidates(
            candidates,
            scores,
            min_image=minimum_image,
            min_text=minimum_text,
            relative_ratio=settings.relative_score_ratio,
            preferred_ids=preferred,
        )
        items = await self.repo.items([hit["itemId"] for hit in candidates])
        valid = []
        removed = False
        for candidate in candidates:
            item = items.get(candidate["itemId"])
            if (
                not item
                or item.publication_state != "published"
                or item.lifecycle != "active"
                or not self.matches(item, filter)
                or not await self.repo.current_sources(item, candidate)
                or not await self.repo.public_images(item.id)
            ):
                removed = True
                continue
            group = (
                0
                if candidate["imageRelevant"] and candidate["textRelevant"]
                else 1
                if candidate["imageRelevant"]
                else 2
            )
            valid.append((item, candidate, group))
        valid.sort(
            key=lambda value: (
                bool(filter.area)
                and filter.area.casefold() not in value[0].found_area.casefold(),
                value[2],
                -value[1]["relevanceScore"]
                * (1 + self.time_bonus(value[0], filter.lost_at)),
                -value[1].get("imageScore", 0),
                -value[1].get("textScore", 0),
            )
        )
        hits = [
            {"rank": index + 1, "item": await self.workflow.response(item, actor)}
            for index, (item, candidate, group) in enumerate(valid[: filter.limit])
        ]
        profile = (
            ("multimodal-fusion-v1" if text else "image-fusion-v1")
            if images and len(images) > 1 or images and text
            else settings.image_search_profile
            if images
            else settings.search_profile
        )
        return {
            "items": hits,
            "mode": mode,
            "searchProfileId": profile,
            "searchProfileVersion": 1,
            "partial": removed and len(hits) < filter.limit,
            "filtersRelaxed": bool(
                filter.area
                and any(
                    filter.area.casefold() not in value[0].found_area.casefold()
                    for value in valid[: filter.limit]
                )
            ),
            "fallbackUrl": "/api/items",
            "rankingMethod": method,
        }
