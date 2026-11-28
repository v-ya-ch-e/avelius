from contextlib import asynccontextmanager

from fastapi import FastAPI
from avelius_contracts.access import install

from .db import check_database
from . import (
    assessment_jobs, attempts, attempts_v2, disclosure, events, lifecycle, media,
    path_activity, path_replay, review, stream_evidence, studio,
)


@asynccontextmanager
async def lifespan(app):
    check_database()
    app.state.can_resume = media.can_resume
    try:
        yield
    finally:
        await media.drain()


app = FastAPI(title="Avelius Encounters", lifespan=lifespan)
install(app)
app.include_router(attempts.router)
app.include_router(attempts_v2.router)
app.include_router(media.router)
app.include_router(stream_evidence.router)
app.include_router(assessment_jobs.router)
app.include_router(path_activity.router)
app.include_router(path_replay.router)
app.include_router(disclosure.router)
app.include_router(events.router)
app.include_router(review.router)
app.include_router(lifecycle.router)
app.include_router(studio.router)


@app.get("/health")
def health():
    check_database()
    return {"status": "ok"}
