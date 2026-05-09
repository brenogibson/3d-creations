"""Track post-processing.

Trackers (even strong ones like ByteTrack) occasionally split a single person
into multiple `track_id`s when the detector misses a few frames (occlusion,
crowd, low contrast) or when the bbox jitters. The result is many short
"lost-tracking" fragments that inflate counts and distort the heatmap.

This module applies three corrections:

1. **Smoothing** — EMA over (foot_x, foot_y) to reduce detector jitter.
2. **Gap merging** — greedy linking of track fragments that are close in
   time and space, with a velocity-consistency check so we don't merge two
   different people who happened to stand near each other.
3. **Short-track filtering** — drop tracks shorter than `min_duration_frames`
   (typically noise from false positives).

All parameters are exposed so they can be tuned per deployment (different
stores, camera angles, and foot traffic call for different thresholds).
"""
from __future__ import annotations

import math
from dataclasses import replace
from typing import List

from ..schemas import Track, TrackPoint


# --------------------------- smoothing ---------------------------

def smooth_track(track: Track, alpha: float = 0.35) -> Track:
    """Exponential moving average on foot coordinates."""
    if not track.points:
        return track
    smoothed: List[TrackPoint] = []
    fx, fy = track.points[0].foot_x, track.points[0].foot_y
    for p in track.points:
        fx = alpha * p.foot_x + (1 - alpha) * fx
        fy = alpha * p.foot_y + (1 - alpha) * fy
        smoothed.append(replace(p, foot_x=fx, foot_y=fy))
    return Track(track_id=track.track_id, points=smoothed)


# --------------------------- gap merging ---------------------------

def _avg_velocity(track: Track, window: int = 10) -> tuple[float, float]:
    """Average per-frame velocity over the last `window` points."""
    pts = track.points[-window:]
    if len(pts) < 2:
        return 0.0, 0.0
    vx = vy = 0.0
    n = 0
    for a, b in zip(pts[:-1], pts[1:]):
        df = max(1, b.frame - a.frame)
        vx += (b.foot_x - a.foot_x) / df
        vy += (b.foot_y - a.foot_y) / df
        n += 1
    if n == 0:
        return 0.0, 0.0
    return vx / n, vy / n


def _predict(track: Track, target_frame: int) -> tuple[float, float]:
    """Linear extrapolation of where the track would be at target_frame."""
    last = track.points[-1]
    vx, vy = _avg_velocity(track)
    df = target_frame - last.frame
    return last.foot_x + vx * df, last.foot_y + vy * df


def merge_broken_tracks(
    tracks: List[Track],
    max_gap_frames: int = 30,
    max_distance_px: float = 80.0,
    velocity_tolerance_px: float = 60.0,
) -> List[Track]:
    """Greedily merge track fragments that plausibly belong to the same person.

    For each track A (sorted by start frame), we look for a candidate B whose
    start_frame lies in (A.end_frame, A.end_frame + max_gap_frames], and whose
    first point is within `max_distance_px` of A's linear prediction at that
    frame. Among valid candidates, we pick the closest one.
    """
    if not tracks:
        return tracks

    # Work on copies sorted by start frame.
    working: List[Track] = [Track(t.track_id, list(t.points)) for t in tracks]
    working.sort(key=lambda t: t.start_frame)

    # We mark absorbed tracks as None in-place.
    merged_into: dict[int, int] = {}

    i = 0
    while i < len(working):
        a = working[i]
        if a is None or not a.points:
            i += 1
            continue

        # Look ahead for a mergeable fragment.
        best_j = -1
        best_dist = float("inf")
        for j in range(i + 1, len(working)):
            b = working[j]
            if b is None or not b.points:
                continue
            gap = b.start_frame - a.end_frame
            if gap <= 0:
                # B starts before A ends — overlap, not a lost-tracking fragment.
                continue
            if gap > max_gap_frames:
                # Tracks are sorted by start_frame, so further j's only get worse.
                break
            pred_x, pred_y = _predict(a, b.start_frame)
            first = b.points[0]
            dist = math.hypot(first.foot_x - pred_x, first.foot_y - pred_y)
            if dist > max_distance_px:
                continue
            # Velocity-consistency guard: if A has a strong direction, B's
            # entry direction shouldn't oppose it dramatically.
            vax, vay = _avg_velocity(a)
            if len(b.points) >= 2:
                vbx = b.points[1].foot_x - b.points[0].foot_x
                vby = b.points[1].foot_y - b.points[0].foot_y
                if math.hypot(vax, vay) > 1.0 and math.hypot(vbx, vby) > 1.0:
                    # cosine similarity
                    dot = vax * vbx + vay * vby
                    mag = math.hypot(vax, vay) * math.hypot(vbx, vby)
                    cos = dot / mag if mag > 0 else 1.0
                    if cos < -0.3:  # opposite directions → different person
                        continue
            if dist < best_dist and dist < velocity_tolerance_px + max_distance_px:
                best_dist = dist
                best_j = j

        if best_j >= 0:
            b = working[best_j]
            # Concatenate B's points into A, keep A's id.
            a.points.extend(b.points)
            merged_into[b.track_id] = a.track_id
            working[best_j] = None  # type: ignore
            # Do NOT advance i — maybe we can merge further fragments into A.
            continue

        i += 1

    return [t for t in working if t is not None and t.points]


# --------------------------- filtering ---------------------------

def filter_short(tracks: List[Track], min_duration_frames: int = 10) -> List[Track]:
    return [t for t in tracks if t.duration_frames >= min_duration_frames]


# --------------------------- top-level ---------------------------

def postprocess_tracks(
    tracks: List[Track],
    smooth_alpha: float = 0.35,
    max_gap_frames: int = 30,
    max_distance_px: float = 80.0,
    min_duration_frames: int = 10,
) -> List[Track]:
    """Full post-processing pipeline. Order matters:

    1. Smooth first so the merge step's velocity estimate isn't polluted by jitter.
    2. Merge broken tracks (main fix for lost-tracking).
    3. Filter out what remains too short — those are either true noise or
       people who only glanced into frame.
    """
    smoothed = [smooth_track(t, alpha=smooth_alpha) for t in tracks]
    merged = merge_broken_tracks(
        smoothed,
        max_gap_frames=max_gap_frames,
        max_distance_px=max_distance_px,
    )
    filtered = filter_short(merged, min_duration_frames=min_duration_frames)
    # Re-sort by start frame for deterministic output.
    filtered.sort(key=lambda t: t.start_frame)
    return filtered


# --------------------------- optional: floor projection ---------------------------

def project_to_floor(tracks: List[Track], homography_3x3) -> List[Track]:
    """Project foot points into a floor-plan coordinate system via a 3x3 homography.

    Stub. Wire in a calibration step (4 pixel<->floor correspondences) and call
    this before building the heatmap if you want a top-down floor heatmap
    instead of a camera-view heatmap.
    """
    import numpy as np  # local import
    H = np.asarray(homography_3x3, dtype=float).reshape(3, 3)
    out: List[Track] = []
    for t in tracks:
        new_pts: List[TrackPoint] = []
        for p in t.points:
            v = H @ np.array([p.foot_x, p.foot_y, 1.0])
            if v[2] != 0:
                nx, ny = v[0] / v[2], v[1] / v[2]
                new_pts.append(replace(p, foot_x=float(nx), foot_y=float(ny)))
        out.append(Track(track_id=t.track_id, points=new_pts))
    return out
