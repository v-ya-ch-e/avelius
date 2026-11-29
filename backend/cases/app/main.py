from contextlib import asynccontextmanager

from fastapi import FastAPI
from avelius_contracts.access import install

from .db import check_database
from . import account_auth, course_enrollment, path_authoring, path_publications


@asynccontextmanager
async def lifespan(app):
    check_database()
    account_auth.validate_configuration()
    yield


app = FastAPI(title="Avelius Cases", lifespan=lifespan)
install(app)
app.include_router(account_auth.router)
app.include_router(course_enrollment.router)
app.include_router(path_authoring.router)
app.include_router(path_publications.router)


@app.get("/health")
def health():
    check_database()
    return {"status": "ok"}
