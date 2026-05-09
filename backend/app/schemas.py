"""Data schemas shared across pipeline and API."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import List, Dict, Any, Optional


@dataclass
class TrackPoint:
    """A single detection attached to a track at a given frame."""
    frame: int
    t: float  # seconds (frame / fps)
    x: float  # bbox center x
    y: float  # bbox center y
    foot_x: float  # bottom-center x (where the person's feet are)
    foot_y: float  # bottom-center y
    w: float
    h: float
    conf: float


@dataclass
class Track:
    """A sequence of points belonging to the same person."""
    track_id: int
    points: List[TrackPoint] = field(default_factory=list)

    @property
    def start_frame(self) -> int:
        return self.points[0].frame if self.points else -1

    @property
    def end_frame(self) -> int:
        return self.points[-1].frame if self.points else -1

    @property
    def duration_frames(self) -> int:
        if not self.points:
            return 0
        return self.end_frame - self.start_frame + 1

    def to_dict(self) -> Dict[str, Any]:
        return {
            "track_id": self.track_id,
            "points": [asdict(p) for p in self.points],
        }


@dataclass
class ProcessingResult:
    """Final result of pipeline: tracks + video metadata + reference frame."""
    width: int
    height: int
    fps: float
    frame_count: int
    tracks: List[Track]
    reference_frame_b64: Optional[str] = None  # JPEG base64 for UI overlay

    def to_dict(self) -> Dict[str, Any]:
        return {
            "width": self.width,
            "height": self.height,
            "fps": self.fps,
            "frame_count": self.frame_count,
            "tracks": [t.to_dict() for t in self.tracks],
            "reference_frame_b64": self.reference_frame_b64,
        }


@dataclass
class JobStatus:
    job_id: str
    state: str  # "pending" | "running" | "done" | "error"
    progress: float = 0.0
    message: str = ""
    result: Optional[ProcessingResult] = None

    def public_dict(self) -> Dict[str, Any]:
        """Status without the heavy result (for polling)."""
        return {
            "job_id": self.job_id,
            "state": self.state,
            "progress": self.progress,
            "message": self.message,
        }
