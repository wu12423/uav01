"""Ultralytics YOLO detector adapter."""

from pathlib import Path
from time import perf_counter
from typing import Optional

from ..common.messages import Detection, PerceptionResult


class YOLODetector:
    def __init__(self, model_path: str, image_size: int = 640, confidence: float = 0.25, device: str = "cpu"):
        model_file = Path(model_path).expanduser()
        if not model_file.is_file():
            raise FileNotFoundError(f"YOLO model not found: {model_file}")
        from ultralytics import YOLO
        self.model = YOLO(str(model_file))
        self.image_size = image_size
        self.confidence = confidence
        self.device = device
        self.last_annotated = None

    def predict(self, image, frame_id: int = 0, capture_timestamp: Optional[float] = None) -> PerceptionResult:
        start = perf_counter()
        results = self.model.predict(source=image, imgsz=self.image_size, conf=self.confidence,
                                     device=self.device, verbose=False)
        elapsed_ms = (perf_counter() - start) * 1000.0
        height, width = image.shape[:2]
        detections = []
        result = results[0]
        self.last_annotated = result.plot()
        if result.boxes is not None:
            for box in result.boxes:
                class_id = int(box.cls.item())
                xyxy = box.xyxy[0].tolist()
                detections.append(Detection(class_id, str(result.names[class_id]), float(box.conf.item()),
                                            float(xyxy[0]), float(xyxy[1]), float(xyxy[2]), float(xyxy[3])))
        return PerceptionResult(frame_id, width, height, detections, elapsed_ms, capture_timestamp)
