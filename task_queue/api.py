import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .broker import Broker, Conflict
from .models import Job, Report, Worker


def create_app(path=None):
    @asynccontextmanager
    async def lifespan(app):
        app.state.broker = Broker(path or os.getenv("QUEUE_DB", "queue.db"))
        yield

    app = FastAPI(title="Dispatch · Task Queue", lifespan=lifespan)
    app.mount("/ui", StaticFiles(directory=Path(__file__).resolve().parents[1] / "frontend",
                                html=True), name="ui")

    @app.exception_handler(Conflict)
    async def conflict(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.get("/", include_in_schema=False)
    def home():
        return RedirectResponse("/ui/")

    @app.get("/health")
    def health():
        return {"status": "healthy"}

    @app.post("/api/jobs", status_code=202)
    def submit(job: Job, idempotency_key: Annotated[str | None, Header(min_length=1, max_length=128)] = None):
        return app.state.broker.submit(job, idempotency_key)

    @app.get("/api/jobs/{job_id}")
    def lookup(job_id: str):
        job = app.state.broker.get(job_id)
        if job is None:
            raise HTTPException(404, "Unknown job")
        return job

    @app.get("/api/overview")
    def overview():
        return app.state.broker.snapshot()

    @app.post("/internal/claim")
    def claim(worker: Worker):
        return app.state.broker.claim(worker.name)

    @app.post("/internal/finish/{job_id}")
    def finish(job_id: str, report: Report):
        if (report.result is None) == (report.error is None):
            raise HTTPException(422, "Send either result or error")
        app.state.broker.finish(job_id, report)
        return {"accepted": True}

    return app
