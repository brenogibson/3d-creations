"""Video-level tracking pipeline: YOLOv8 detection + ByteTrack association.

Why ByteTrack?
--------------
ByteTrack (Zhang et al., 2021) is one of the strongest MOT baselines for
pedestrian tracking: it keeps *all* detections (even low-score ones) and
associates them in two stages, which drastically reduces ID switches caused
by partial occlusions — a frequent problem in retail CCTV footage.

Ultralytics ships with a ByteTrack implementation out of the box
(`tracker="bytetrack.yaml"`), so we use `model.track(...)` which internally
runs detection + association frame-by-frame and assigns stable track ids.
"""
from __future__ import annotations

import base64
from typing import Callable, Optional, Tuple

from ..schemas import ProcessingResult, Track, TrackPoint


ProgressFn = Callable[[float, str], None]


def _encode_frame_jpeg_b64(frame) -> str:
    import cv2  # type: ignore
    ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 82])
    if not ok:
        return ""
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")


def run_tracking(
    video_path: str,
    weights: str = "yolov8n.pt",
    conf: float = 0.35,
    imgsz: int = 640,
    device: Optional[str] = None,
    tracker_cfg: str = "bytetrack.yaml",
    sample_stride: int = 1,
    progress: Optional[ProgressFn] = None,
) -> ProcessingResult:
    """Run detection+tracking over a video file and return a ProcessingResult.

    Parameters
    ----------
    video_path : str
        Path to the input video (any format OpenCV / ffmpeg can read).
    weights : str
        YOLOv8 weights. `yolov8n.pt` on first run triggers an automatic download.
    sample_stride : int
        Process 1 of every `sample_stride` frames. Use >1 to speed up long videos.
    progress : callable(float, str) | None
        Called periodically with (fraction_0_to_1, message).
    """
    import cv2  # type: ignore
    from ultralytics import YOLO  # type: ignore

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {video_path}")

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

    model = YOLO(weights)
    tracks: dict[int, Track] = {}
    reference_b64: Optional[str] = None

    frame_idx = 0
    processed = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break

        if reference_b64 is None:
            # Use first frame as the canvas background for the UI.
            reference_b64 = _encode_frame_jpeg_b64(frame)

        if frame_idx % sample_stride == 0:
            results = model.track(
                source=frame,
                classes=[0],                # person only (COCO)
                conf=conf,
                imgsz=imgsz,
                device=device,
                tracker=tracker_cfg,
                persist=True,               # keep tracker state across calls
                verbose=False,
            )
            if results and results[0].boxes is not None:
                boxes = results[0].boxes
                if boxes.id is not None:
                    ids = boxes.id.int().cpu().tolist()
                    xyxy = boxes.xyxy.cpu().tolist()
                    confs = boxes.conf.cpu().tolist() if boxes.conf is not None else [1.0] * len(ids)
                    for tid, (x1, y1, x2, y2), cf in zip(ids, xyxy, confs):
                        w = x2 - x1
                        h = y2 - y1
                        cx = x1 + w / 2.0
                        cy = y1 + h / 2.0
                        foot_x = cx
                        foot_y = y2  # bottom-center (where feet are)
                        pt = TrackPoint(
                            frame=frame_idx,
                            t=frame_idx / fps if fps > 0 else float(frame_idx),
                            x=cx, y=cy,
                            foot_x=foot_x, foot_y=foot_y,
                            w=w, h=h,
                            conf=float(cf),
                        )
                        tracks.setdefault(tid, Track(track_id=int(tid))).points.append(pt)
            processed += 1

        frame_idx += 1
        if progress and frame_count > 0 and frame_idx % 10 == 0:
            progress(frame_idx / frame_count, f"frame {frame_idx}/{frame_count}")

    cap.release()
    if progress:
        progress(1.0, f"processed {processed} frames, {len(tracks)} raw tracks")

    return ProcessingResult(
        width=width,
        height=height,
        fps=fps,
        frame_count=frame_count,
        tracks=list(tracks.values()),
        reference_frame_b64=reference_b64,
    )
