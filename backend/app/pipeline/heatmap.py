"""Server-side heatmap rendering (optional).

The frontend renders the interactive heatmap in Canvas so sliders respond
instantly, but we expose a server-side implementation too for:
  - batch export of PNG overlays from the CLI
  - thumbnails returned in API responses
"""
from __future__ import annotations

from typing import List, Optional

from ..schemas import Track


def render_heatmap_png(
    tracks: List[Track],
    width: int,
    height: int,
    sigma: float = 24.0,
    intensity: float = 1.0,
    background_b64: Optional[str] = None,
) -> bytes:
    """Render a heatmap overlay PNG.

    sigma     : Gaussian blur radius in px → controls "sensitivity"/spread.
    intensity : multiplicative gain applied before colormapping.
    """
    import numpy as np  # type: ignore
    import cv2  # type: ignore

    acc = np.zeros((height, width), dtype=np.float32)
    for t in tracks:
        for p in t.points:
            x = int(round(p.foot_x))
            y = int(round(p.foot_y))
            if 0 <= x < width and 0 <= y < height:
                acc[y, x] += 1.0

    if sigma > 0:
        k = max(3, int(6 * sigma) | 1)  # odd kernel size
        acc = cv2.GaussianBlur(acc, (k, k), sigma)

    if acc.max() > 0:
        acc = acc / acc.max()
    acc = np.clip(acc * intensity, 0.0, 1.0)
    heat_u8 = (acc * 255).astype(np.uint8)
    color = cv2.applyColorMap(heat_u8, cv2.COLORMAP_JET)

    if background_b64:
        import base64
        raw = background_b64.split(",", 1)[-1]
        buf = np.frombuffer(base64.b64decode(raw), dtype=np.uint8)
        bg = cv2.imdecode(buf, cv2.IMREAD_COLOR)
        if bg is not None and bg.shape[:2] == (height, width):
            alpha = 0.55
            color = (bg.astype(np.float32) * (1 - alpha) + color.astype(np.float32) * alpha).astype(np.uint8)

    ok, out = cv2.imencode(".png", color)
    if not ok:
        return b""
    return out.tobytes()
