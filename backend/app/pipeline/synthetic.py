"""Synthetic track generator for demo / tests.

Simulates a retail floor 1280x720 with three hotspots:
  - entrance (bottom-center)
  - checkout queue (right side)
  - central aisle

Each synthetic "customer" enters at the entrance, drifts toward one of the
hotspots, lingers, then exits. We intentionally *break* some tracks into
fragments so the post-processing re-linking has something to fix — making
the demo realistic.
"""
from __future__ import annotations

import math
import random
from typing import List, Tuple

from ..schemas import ProcessingResult, Track, TrackPoint


def _segment(
    track_id: int,
    start_frame: int,
    path: List[Tuple[float, float]],
    steps_per_leg: int = 30,
    fps: float = 25.0,
    jitter: float = 2.5,
) -> Track:
    pts: List[TrackPoint] = []
    frame = start_frame
    for (x0, y0), (x1, y1) in zip(path[:-1], path[1:]):
        for k in range(steps_per_leg):
            u = k / steps_per_leg
            x = x0 + (x1 - x0) * u + random.uniform(-jitter, jitter)
            y = y0 + (y1 - y0) * u + random.uniform(-jitter, jitter)
            pts.append(TrackPoint(
                frame=frame,
                t=frame / fps,
                x=x, y=y - 60,           # torso center, 60px above feet
                foot_x=x, foot_y=y,
                w=40, h=120, conf=0.9,
            ))
            frame += 1
    return Track(track_id=track_id, points=pts)


def generate_demo(
    width: int = 1280,
    height: int = 720,
    n_customers: int = 28,
    fps: float = 25.0,
    seed: int = 7,
) -> ProcessingResult:
    random.seed(seed)

    entrance = (width / 2, height - 30)
    hotspots = [
        (width * 0.80, height * 0.55),  # checkout
        (width * 0.50, height * 0.40),  # central aisle
        (width * 0.22, height * 0.55),  # left shelves
    ]

    all_tracks: List[Track] = []
    next_id = 1
    cur_frame = 0

    for _ in range(n_customers):
        hot = random.choice(hotspots)
        # Each customer walks entrance -> hotspot -> lingers -> exits through entrance.
        linger_target = (
            hot[0] + random.uniform(-40, 40),
            hot[1] + random.uniform(-30, 30),
        )
        path = [entrance, hot, linger_target, entrance]

        start = cur_frame + random.randint(0, 40)

        # With 40% probability, *break* the trajectory in two to simulate lost-tracking.
        if random.random() < 0.4 and len(path) > 2:
            split_idx = random.randint(1, len(path) - 1)
            first_path = path[: split_idx + 1]
            second_path = path[split_idx:]
            a = _segment(next_id, start, first_path, fps=fps)
            all_tracks.append(a)
            next_id += 1
            # small gap of 4..18 frames and a small spatial drift
            gap = random.randint(4, 18)
            drift_x = random.uniform(-15, 15)
            drift_y = random.uniform(-15, 15)
            b_start = a.points[-1].frame + gap
            shifted_path = [(x + drift_x, y + drift_y) for (x, y) in second_path]
            b = _segment(next_id, b_start, shifted_path, fps=fps)
            all_tracks.append(b)
            next_id += 1
        else:
            all_tracks.append(_segment(next_id, start, path, fps=fps))
            next_id += 1

        cur_frame = start + random.randint(20, 90)

    frame_count = max((t.end_frame for t in all_tracks), default=0) + 1

    return ProcessingResult(
        width=width,
        height=height,
        fps=fps,
        frame_count=frame_count,
        tracks=all_tracks,
        reference_frame_b64=None,  # frontend will show a neutral background
    )
