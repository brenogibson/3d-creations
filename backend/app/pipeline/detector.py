"""YOLOv8-based person detector.

We wrap Ultralytics' YOLO so the rest of the pipeline is decoupled from the
specific library/version. The tracker module piggy-backs on the same model
(Ultralytics bundles ByteTrack), but we keep this wrapper separate to make
it easy to swap in a different detector (e.g. RT-DETR, YOLOv9) later.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional


@dataclass
class Detection:
    x1: float
    y1: float
    x2: float
    y2: float
    conf: float
    cls: int


class PersonDetector:
    """Thin wrapper around Ultralytics YOLO for person-only detection.

    Parameters
    ----------
    weights : str
        Model weights. Defaults to "yolov8n.pt" (nano) which downloads on first use.
        Use "yolov8s.pt" / "yolov8m.pt" for better accuracy.
    conf : float
        Minimum detection confidence.
    imgsz : int
        Inference size (longer side). 640 is a good default.
    device : str
        "cpu", "cuda:0", or "mps" (Apple). Auto-detected if None.
    """

    PERSON_CLASS_ID = 0  # COCO

    def __init__(
        self,
        weights: str = "yolov8n.pt",
        conf: float = 0.35,
        imgsz: int = 640,
        device: Optional[str] = None,
    ) -> None:
        # Deferred import so the module can be imported in demo-only environments
        # where Ultralytics / torch aren't installed.
        from ultralytics import YOLO  # type: ignore

        self._YOLO = YOLO
        self.model = YOLO(weights)
        self.conf = conf
        self.imgsz = imgsz
        self.device = device

    def detect(self, frame) -> List[Detection]:
        results = self.model.predict(
            frame,
            classes=[self.PERSON_CLASS_ID],
            conf=self.conf,
            imgsz=self.imgsz,
            device=self.device,
            verbose=False,
        )
        out: List[Detection] = []
        if not results:
            return out
        r = results[0]
        if r.boxes is None:
            return out
        for b in r.boxes:
            x1, y1, x2, y2 = map(float, b.xyxy[0].tolist())
            conf = float(b.conf[0].item()) if b.conf is not None else 0.0
            cls = int(b.cls[0].item()) if b.cls is not None else -1
            out.append(Detection(x1, y1, x2, y2, conf, cls))
        return out
