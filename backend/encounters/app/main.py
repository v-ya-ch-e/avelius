from contextlib import asynccontextmanager

from fastapi import FastAPI
from avelius_contracts.access import install

from .db import check_database
from . import attempts


@asynccontextmanager
async def lifespan(app):
    check_database()
    yield


app = FastAPI(title="Avelius Encounters", lifespan=lifespan)
install(app)
app.include_router(attempts.router)


@app.get("/health")
def health():
    check_database()
    return {"status": "ok"}
