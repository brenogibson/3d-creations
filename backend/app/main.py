"""FastAPI application.

Endpoints
---------
POST  /api/jobs                 → upload a video, start processing, returns job_id
POST  /api/jobs/demo            → create a synthetic demo job (no video needed)
GET   /api/jobs/{id}            → polling: state/progress/message
GET   /api/jobs/{id}/result     → full result (tracks + reference frame)
GET   /api/jobs/{id}/heatmap    → server-side rendered PNG overlay (optional)
GET   /api/health               → liveness

The heavy processing runs in a BackgroundTask. For multi-worker production,
replace the in-memory store with Redis and use a task queue (Celery / RQ / SQS).
"""
from __future__ import annotations

import os
import shutil
import uuid
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, UploadFile, File, BackgroundTasks, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, JSONResponse

from .schemas import JobStatus, ProcessingResult
from .store import store
from .pipeline.postprocess import postprocess_tracks
from .pipeline.synthetic import generate_demo


# --------------------------- config ---------------------------

UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "backend/uploads")).resolve()
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "500"))
ALLOWED_EXT = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",")


app = FastAPI(title="Store Heatmap API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


# --------------------------- helpers ---------------------------

def _new_job() -> JobStatus:
    job = JobStatus(job_id=str(uuid.uuid4()), state="pending", progress=0.0, message="queued")
    store.put(job)
    return job


def _run_video_job(job_id: str, video_path: str) -> None:
    """Background worker: YOLOv8 + ByteTrack + postprocess."""
    try:
        store.update(job_id, state="running", message="loading model")
        # Deferred import so the demo endpoint works even if Ultralytics
        # isn't installed in the environment.
        from .pipeline.tracker import run_tracking

        def _progress(frac: float, msg: str) -> None:
            store.update(job_id, progress=max(0.0, min(frac * 0.9, 0.9)), message=msg)

        result = run_tracking(video_path, progress=_progress)

        store.update(job_id, progress=0.92, message="post-processing tracks")
        result.tracks = postprocess_tracks(result.tracks)

        store.update(job_id, state="done", progress=1.0, message="complete", result=result)
    except Exception as exc:  # noqa: BLE001
        store.update(job_id, state="error", message=f"{type(exc).__name__}: {exc}")
    finally:
        # Clean up the uploaded file — we already extracted what we need.
        try:
            os.remove(video_path)
        except OSError:
            pass


def _run_demo_job(job_id: str, n_customers: int, seed: int) -> None:
    try:
        store.update(job_id, state="running", progress=0.2, message="generating synthetic tracks")
        result = generate_demo(n_customers=n_customers, seed=seed)
        store.update(job_id, progress=0.8, message="post-processing")
        # This is where the broken tracks injected by `synthetic.py` get re-linked.
        result.tracks = postprocess_tracks(result.tracks)
        store.update(job_id, state="done", progress=1.0, message="complete", result=result)
    except Exception as exc:  # noqa: BLE001
        store.update(job_id, state="error", message=f"{type(exc).__name__}: {exc}")


# --------------------------- endpoints ---------------------------

@app.get("/api/health")
def health() -> dict:
    return {"ok": True}


@app.post("/api/jobs")
async def create_job(
    background_tasks: BackgroundTasks,
    video: UploadFile = File(...),
) -> dict:
    ext = Path(video.filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(status_code=400, detail=f"unsupported extension {ext!r}")

    job = _new_job()
    dst = UPLOAD_DIR / f"{job.job_id}{ext}"
    size = 0
    limit = MAX_UPLOAD_MB * 1024 * 1024
    with dst.open("wb") as f:
        while chunk := await video.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                f.close()
                dst.unlink(missing_ok=True)
                store.update(job.job_id, state="error", message="file too large")
                raise HTTPException(status_code=413, detail=f"file exceeds {MAX_UPLOAD_MB} MB")
            f.write(chunk)

    background_tasks.add_task(_run_video_job, job.job_id, str(dst))
    return job.public_dict()


@app.post("/api/jobs/demo")
def create_demo_job(
    background_tasks: BackgroundTasks,
    n_customers: int = Query(28, ge=1, le=500),
    seed: int = Query(7),
) -> dict:
    job = _new_job()
    background_tasks.add_task(_run_demo_job, job.job_id, n_customers, seed)
    return job.public_dict()


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str) -> dict:
    job = store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return job.public_dict()


@app.get("/api/jobs/{job_id}/result")
def get_job_result(job_id: str):
    job = store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    if job.state != "done" or job.result is None:
        raise HTTPException(status_code=409, detail=f"job state is {job.state!r}")
    return JSONResponse(job.result.to_dict())


@app.get("/api/jobs/{job_id}/heatmap")
def get_job_heatmap(
    job_id: str,
    sigma: float = Query(24.0, ge=1.0, le=200.0),
    intensity: float = Query(1.0, ge=0.0, le=10.0),
    with_background: bool = Query(True),
):
    """Optional: server-side PNG heatmap. Frontend uses its own canvas for
    interactive sliders; this exists for PNG export or third-party consumers."""
    from .pipeline.heatmap import render_heatmap_png

    job = store.get(job_id)
    if job is None or job.result is None:
        raise HTTPException(status_code=404, detail="job/result not found")
    r: ProcessingResult = job.result
    png = render_heatmap_png(
        r.tracks, r.width, r.height,
        sigma=sigma, intensity=intensity,
        background_b64=r.reference_frame_b64 if with_background else None,
    )
    return Response(content=png, media_type="image/png")
