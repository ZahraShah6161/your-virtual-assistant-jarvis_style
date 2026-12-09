import os
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.auth import AuthUser, current_user
from app.voice import router as voice_router

VERSION = "0.1.0"


class HealthResponse(BaseModel):
    status: str
    version: str


class MeResponse(BaseModel):
    id: str
    email: str


def cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


app = FastAPI(title="Assistant API", version=VERSION)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# Every route on this router requires a Supabase user access token.
# /health stays on the app itself so it can be checked without one.
protected = APIRouter(dependencies=[Depends(current_user)])


@app.get("/health")
def health() -> HealthResponse:
    return HealthResponse(status="ok", version=VERSION)


@protected.get("/me")
def me(user: Annotated[AuthUser, Depends(current_user)]) -> MeResponse:
    return MeResponse(id=user.id, email=user.email)


protected.include_router(voice_router)
app.include_router(protected)
