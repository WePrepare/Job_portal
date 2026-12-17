"""M22 - Jobs · standalone application.

Runs this module ALONE on its reserved port:

    uvicorn backend_M22_Jobs.app:app --reload --port 8122

Ports: Company_Guider/PORTS.txt.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from ai_core.db import create_all, engine
from ai_core.signed_identity import install_from_env
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import models  # noqa: F401  (registers tables on SQLModel.metadata)
from .analysis import router as analysis_router
from .router import router
from .schema import ensure_schema
from .student import router as student_router

log = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # With IDENTITY_SECRET set (the shell's), only the shell's signed X-Identity names
    # a caller; X-Role and X-Candidate-Id no longer do (FINDINGS B2). A deployment sets
    # AI_REQUIRE_SIGNED_IDENTITY=1 so a missing secret stops the boot, here, loudly.
    install_from_env()
    # create_all() creates missing TABLES only; ensure_schema() adds columns a
    # model gained since an older dev.db was made. Additive only - see schema.py.
    create_all()
    for change in ensure_schema(engine):
        log.info("schema: added missing column %s", change)
    yield


app = FastAPI(title="M22 - Jobs", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(router)
app.include_router(student_router)
app.include_router(analysis_router)


@app.get("/health", tags=["meta"])
def health() -> dict[str, str]:
    return {"status": "ok", "module": "M22"}


@app.get("/status", tags=["meta"])
def status() -> dict[str, str]:
    # Static on purpose: Platform_Core's module_status table has no M22 row.
    return {"module": "M22", "name": "Jobs"}
