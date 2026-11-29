from contextlib import asynccontextmanager

from fastapi import FastAPI
from avelius_contracts.access import install

from .db import check_database
from . import archive, assessment_jobs, attempts_v2, live_progress, media, path_activity, path_replay, stream_evidence, student_results


@asynccontextmanager
async def lifespan(app):
    check_database()
    app.state.can_resume = media.can_resume
    app.state.resume_pending = media.resume_pending
    try:
        yield
    finally:
        await media.drain()


app = FastAPI(title="Avelius Encounters", lifespan=lifespan)
install(app)
app.include_router(archive.router)
app.include_router(attempts_v2.router)
app.include_router(media.router)
app.include_router(stream_evidence.router)
app.include_router(assessment_jobs.router)
app.include_router(live_progress.router)
app.include_router(path_activity.router)
app.include_router(student_results.router)
app.include_router(path_replay.router)


@app.get("/health")
def health():
    check_database()
    return {"status": "ok"}
