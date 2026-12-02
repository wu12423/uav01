"""集中定义 JSON 检测协议及源帧 Header 适配，算法层不依赖 ROS。"""

import json
from dataclasses import asdict

from uav01_baseline.validation import finite_number
from uav01_baseline.messages import Detection, PerceptionResult

SCHEMA_VERSION = 2


def source_header(frame_id: int, monotonic_ns: int = None) -> str:
    """当前专用图像话题的帧序号编码；不应作为 TF 坐标系使用。"""
    if type(frame_id) is not int or frame_id < 0:
        raise ValueError("invalid frame_id")
    if monotonic_ns is not None and (type(monotonic_ns) is not int or monotonic_ns < 0):
        raise ValueError("invalid monotonic_ns")
    suffix = "" if monotonic_ns is None else f":mono_ns:{monotonic_ns}"
    return f"source_frame:{frame_id}{suffix}"


def parse_source_header(value: str) -> int:
    """严格解析本基线的源帧标识。"""
    prefix = "source_frame:"
    frame_id, _ = parse_source_header_metadata(value)
    return frame_id


def parse_source_header_metadata(value: str):
    """解析帧编号及可选的同机单调注入时刻，兼容旧 Header。"""
    prefix = "source_frame:"
    parts = value.split(":")
    if len(parts) not in (2, 4) or parts[0] != "source_frame":
        raise ValueError(f"invalid source header: {value!r}")
    if not parts[1].isascii() or not parts[1].isdigit():
        raise ValueError(f"invalid source header: {value!r}")
    monotonic_ns = None
    if len(parts) == 4:
        if parts[2] != "mono_ns" or not parts[3].isascii() or not parts[3].isdigit():
            raise ValueError(f"invalid source header: {value!r}")
        monotonic_ns = int(parts[3])
    return int(parts[1]), monotonic_ns


def encode_perception(result: PerceptionResult, capture_monotonic_ns=None) -> str:
    """编码检测结果；计时事件单独写入 CSV，避免混用协议与测量字段。"""
    return json.dumps({"schema_version": SCHEMA_VERSION, "frame_id": result.frame_id,
                       "inject_time_unix_sec": result.capture_timestamp,
                       "capture_monotonic_ns": (capture_monotonic_ns if capture_monotonic_ns is not None
                                                 else result.capture_monotonic_ns),
                       "image_width": result.image_width, "image_height": result.image_height,
                       "detections": [asdict(d) for d in result.detections]}, allow_nan=False,
                      separators=(",", ":"))


def decode_perception(payload: str) -> PerceptionResult:
    """验证协议版本、源帧、图像尺寸和检测框后还原感知结果。"""
    data = json.loads(payload)
    if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("unsupported detection schema")
    for key in ("frame_id", "image_width", "image_height"):
        if type(data.get(key)) is not int or data[key] < (0 if key == "frame_id" else 1):
            raise ValueError(f"invalid {key}")
    timestamp = finite_number("inject_time_unix_sec", data["inject_time_unix_sec"])
    if not isinstance(data["detections"], list):
        raise ValueError("detections must be a list")
    detections = []
    for value in data["detections"]:
        box = Detection(**value)
        if type(box.class_id) is not int or box.class_id < 0 or not isinstance(box.class_name, str):
            raise ValueError("invalid detection class")
        if finite_number("confidence", box.confidence) > 1:
            raise ValueError("invalid confidence")
        for key in ("x1", "y1", "x2", "y2"):
            finite_number(key, getattr(box, key), minimum=-float("inf"))
        if box.x2 < box.x1 or box.y2 < box.y1:
            raise ValueError("invalid bounding box")
        detections.append(box)
    monotonic_ns = data.get("capture_monotonic_ns")
    if monotonic_ns is not None and (type(monotonic_ns) is not int or monotonic_ns < 0):
        raise ValueError("invalid capture_monotonic_ns")
    return PerceptionResult(data["frame_id"], data["image_width"], data["image_height"],
                            detections, capture_timestamp=timestamp,
                            capture_monotonic_ns=monotonic_ns)
