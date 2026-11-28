from contextlib import asynccontextmanager

from fastapi import FastAPI
from avelius_contracts.access import install

from .db import check_database


@asynccontextmanager
async def lifespan(app):
    check_database()
    yield


app = FastAPI(title="Avelius Encounters", lifespan=lifespan)
install(app)


@app.get("/health")
def health():
    check_database()
    return {"status": "ok"}
