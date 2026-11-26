"""Bounded RAM-only processing jobs; originals are never made durable."""

import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from backend.app.shared.dependencies import get_actor
from backend.app.shared.errors import ApiError


class Jobs:
    def __init__(self):
        self.jobs = {}
        self.active = 0

    def start(self, actor, operation):
        now = datetime.now(timezone.utc)
        self.jobs = {
            key: value
            for key, value in self.jobs.items()
            if value[1] > now or not value[2].done()
        }
        if self.active >= 4 or len(self.jobs) >= 128:
            raise ApiError(503, "AI request capacity is exhausted; retry shortly.")
        self.active += 1
        identifier = uuid4()

        async def run():
            try:
                async with asyncio.timeout(1800):
                    return (200, await operation())
            except ApiError as error:
                return (
                    getattr(error, "status", getattr(error, "status_code", 400)),
                    {"title": str(getattr(error, "title", error))},
                )
            except asyncio.CancelledError:
                raise
            except Exception:
                return (
                    503,
                    {"title": "Processing interrupted; upload again to retry."},
                )
            finally:
                self.active -= 1

        self.jobs[identifier] = (
            actor,
            now + timedelta(minutes=35),
            asyncio.create_task(run()),
        )
        return JSONResponse(
            {"status": "processing"},
            status_code=202,
            headers={"Location": f"/api/jobs/{identifier}"},
        )

    async def close(self):
        tasks = [value[2] for value in self.jobs.values()]
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self.jobs.clear()


router = APIRouter(prefix="/api/jobs", tags=["Jobs"])


@router.get("/{identifier}")
async def get_job(
    identifier: __import__("uuid").UUID, request: Request, actor=Depends(get_actor)
):
    job = request.app.state.jobs.jobs.get(identifier)
    if not job or job[0] != actor.id or job[1] <= datetime.now(timezone.utc):
        raise ApiError(
            404, "Job not found; interrupted processing requires another upload."
        )
    if not job[2].done():
        return JSONResponse(
            {"status": "processing"},
            status_code=202,
            headers={"Location": f"/api/jobs/{identifier}"},
        )
    status, payload = job[2].result()
    from fastapi.encoders import jsonable_encoder

    return JSONResponse(jsonable_encoder(payload), status_code=status)
