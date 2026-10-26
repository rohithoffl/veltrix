from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .db import init_schema
from .routers import admin, attendance, auth, memberships, payments, shop, trainers


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_schema()
    yield


app = FastAPI(title="Veltrix API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.frontend_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

for module in (auth, memberships, shop, payments, attendance, trainers, admin):
    app.include_router(module.router)


@app.get("/health")
def health():
    return {"status": "ok"}
