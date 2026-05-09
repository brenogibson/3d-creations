"""Offline CLI entry point.

Examples
--------
# Process a video end-to-end and export tracks + heatmap PNG.
python -m backend.cli --video store.mp4 \
    --out-tracks tracks.json --out-heatmap heat.png

# Generate a synthetic demo dataset (no OpenCV/YOLO required).
python -m backend.cli --demo --out-tracks demo.json

# Tune the post-processing knobs.
python -m backend.cli --video store.mp4 --min-duration 15 \
    --max-gap 40 --max-distance 100
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.pipeline.postprocess import postprocess_tracks
from app.pipeline.synthetic import generate_demo


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Store heatmap offline pipeline")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--video", type=str, help="Path to input video")
    src.add_argument("--demo", action="store_true", help="Use synthetic demo data")

    ap.add_argument("--out-tracks", type=str, default="tracks.json")
    ap.add_argument("--out-heatmap", type=str, default=None,
                    help="If set, renders a PNG heatmap to this path")

    # detector / tracker
    ap.add_argument("--weights", type=str, default="yolov8n.pt")
    ap.add_argument("--conf", type=float, default=0.35)
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--device", type=str, default=None)
    ap.add_argument("--stride", type=int, default=1,
                    help="Process 1 of every N frames")

    # post-processing
    ap.add_argument("--smooth-alpha", type=float, default=0.35)
    ap.add_argument("--max-gap", type=int, default=30)
    ap.add_argument("--max-distance", type=float, default=80.0)
    ap.add_argument("--min-duration", type=int, default=10)

    # heatmap render
    ap.add_argument("--sigma", type=float, default=24.0)
    ap.add_argument("--intensity", type=float, default=1.0)
    return ap


def main() -> int:
    args = _build_parser().parse_args()

    if args.demo:
        result = generate_demo()
    else:
        # Import lazily so the demo path works without OpenCV/YOLO installed.
        from app.pipeline.tracker import run_tracking
        result = run_tracking(
            args.video,
            weights=args.weights,
            conf=args.conf,
            imgsz=args.imgsz,
            device=args.device,
            sample_stride=args.stride,
            progress=lambda f, m: print(f"[{f * 100:5.1f}%] {m}", file=sys.stderr),
        )

    raw_n = len(result.tracks)
    result.tracks = postprocess_tracks(
        result.tracks,
        smooth_alpha=args.smooth_alpha,
        max_gap_frames=args.max_gap,
        max_distance_px=args.max_distance,
        min_duration_frames=args.min_duration,
    )
    print(f"tracks: {raw_n} raw → {len(result.tracks)} after post-processing", file=sys.stderr)

    Path(args.out_tracks).write_text(json.dumps(result.to_dict(), indent=2))
    print(f"wrote {args.out_tracks}", file=sys.stderr)

    if args.out_heatmap:
        from app.pipeline.heatmap import render_heatmap_png
        png = render_heatmap_png(
            result.tracks, result.width, result.height,
            sigma=args.sigma, intensity=args.intensity,
            background_b64=result.reference_frame_b64,
        )
        Path(args.out_heatmap).write_bytes(png)
        print(f"wrote {args.out_heatmap}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    sys.exit(main())
