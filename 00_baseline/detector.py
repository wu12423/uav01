"""将 Ultralytics YOLO 的输出转换为基线共用的感知结果。"""

from pathlib import Path
from time import perf_counter
import time
from typing import Optional

from .messages import Detection, PerceptionResult
from .config import InferenceConfig


class YOLODetector:
    """封装模型加载、单帧检测和检测框格式转换。"""

    def __init__(self, model_path: str, image_size: int = 640, confidence: float = 0.25,
                 device: str = "cpu", annotate: bool = False):
        """检查并加载模型权重，保存推理配置。

        :param model_path: 模型权重文件路径，支持 ``~`` 用户目录展开。
        :param image_size: 传给 YOLO 的推理输入尺寸。
        :param confidence: 检测框的最低置信度阈值。
        :param device: 推理设备标识，例如 ``cpu``。
        :param annotate: 是否生成标注图；实验计时默认不绘图。
        :raises FileNotFoundError: 模型权重文件不存在。
        """
        InferenceConfig(image_size, confidence, device)
        model_file = Path(model_path).expanduser()
        if not model_file.is_file():
            raise FileNotFoundError(f"YOLO model not found: {model_file}")
        from ultralytics import YOLO
        self.model = YOLO(str(model_file))
        self.image_size = image_size
        self.confidence = confidence
        self.device = device
        self.annotate = annotate
        self.last_annotated = None
        self.last_model_start_monotonic_ns = None
        self.last_model_end_monotonic_ns = None

    def predict(self, image, frame_id: int = 0,
                capture_timestamp: Optional[float] = None) -> PerceptionResult:
        """调用 YOLO 检测单帧图像，并转换为统一的感知结果。

        :param image: 输入图像；其前两个维度依次为高度和宽度。
        :param frame_id: 源帧编号，原样写入返回结果以便跨阶段关联。
        :param capture_timestamp: 源帧时间戳，单位为秒；缺省时为 ``None``。
        :returns: 图像尺寸、检测框、推理调用耗时（毫秒）及源帧信息。
        :rtype: PerceptionResult
        """
        self.last_model_start_monotonic_ns = time.monotonic_ns()
        start = perf_counter()
        results = self.model.predict(source=image, imgsz=self.image_size, conf=self.confidence,
                                     device=self.device, verbose=False)
        elapsed_ms = (perf_counter() - start) * 1000.0
        self.last_model_end_monotonic_ns = time.monotonic_ns()
        height, width = image.shape[:2]
        detections = []
        result = results[0]
        self.last_annotated = result.plot() if self.annotate else None
        if result.boxes is not None:
            for box in result.boxes:
                class_id = int(box.cls.item())
                xyxy = box.xyxy[0].tolist()
                detections.append(Detection(class_id, str(result.names[class_id]), float(box.conf.item()),
                                            float(xyxy[0]), float(xyxy[1]), float(xyxy[2]), float(xyxy[3])))
        return PerceptionResult(frame_id, width, height, detections, elapsed_ms, capture_timestamp)
