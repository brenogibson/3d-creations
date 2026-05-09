"""In-memory job store.

Trivial single-process store for demo / small deployments. For production,
swap for Redis or a DB: the interface is just get/set/update.
"""
from __future__ import annotations

import threading
from typing import Dict, Optional

from .schemas import JobStatus


class JobStore:
    def __init__(self) -> None:
        self._jobs: Dict[str, JobStatus] = {}
        self._lock = threading.Lock()

    def put(self, job: JobStatus) -> None:
        with self._lock:
            self._jobs[job.job_id] = job

    def get(self, job_id: str) -> Optional[JobStatus]:
        with self._lock:
            return self._jobs.get(job_id)

    def update(self, job_id: str, **kwargs) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            for k, v in kwargs.items():
                setattr(job, k, v)


store = JobStore()
