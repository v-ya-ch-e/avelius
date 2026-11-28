from contextlib import asynccontextmanager

from fastapi import FastAPI
from avelius_contracts.access import install

from .db import check_database
from . import authoring, publications, path_authoring, path_publications


@asynccontextmanager
async def lifespan(app):
    check_database()
    yield


app = FastAPI(title="Avelius Cases", lifespan=lifespan)
install(app)
app.include_router(authoring.router)
app.include_router(publications.router)
app.include_router(path_authoring.router)
app.include_router(path_publications.router)


@app.get("/health")
def health():
    check_database()
    return {"status": "ok"}
