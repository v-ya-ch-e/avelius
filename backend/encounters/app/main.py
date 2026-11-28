from contextlib import asynccontextmanager

from fastapi import FastAPI

from .db import check_database


@asynccontextmanager
async def lifespan(app):
    check_database()
    yield


app = FastAPI(title="Avelius Encounters", lifespan=lifespan)


@app.get("/health")
def health():
    check_database()
    return {"status": "ok"}
