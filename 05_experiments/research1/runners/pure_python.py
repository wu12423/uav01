"""纯 Python 固定配置对照入口：独立输出目录、配置快照和可靠资源释放。"""

import argparse
import os
import time
from contextlib import closing
from pathlib import Path

import cv2
import yaml

from uav01_experiments.common.experiment_io import prepare_output, provenance, rows, stamp, write_json
from uav01_baseline.pipeline import process_frame
from uav01_baseline.policy import RulePolicy
from uav01_baseline.detector import YOLODetector
from uav01_baseline.config import InferenceConfig, validate_threshold
from uav01_experiments.common.paths import (
    project_root as resolve_project_root, data_root as resolve_data_root,
    model_root as resolve_model_root, results_root as resolve_results_root,
    safe_results_path,
)

FIELDS = ["frame_id", "source", "capture_timestamp", "target_visible", "target_class",
          "target_confidence", "target_error", "action", "inference_time_ms", "model_call_ms",
          "detector_call_ms", "decision_time_ms", "total_time_ms", "selected_box"]


def load_config(path: Path) -> dict:
    """读取 YAML 映射；空文件或其他类型不是有效实验配置。"""
    with path.open(encoding="utf-8") as stream:
        config = yaml.safe_load(stream)
    if not isinstance(config, dict):
        raise ValueError("configuration must be a YAML mapping")
    return config


def iter_frames(source: Path):
    """遍历图片或视频；正常结束、提前关闭和异常均释放 VideoCapture。"""
    image = cv2.imread(str(source))
    if image is not None:
        yield 0, image
        return
    capture = cv2.VideoCapture(str(source))
    try:
        if not capture.isOpened():
            raise ValueError(f"source is not a readable image or video: {source}")
        frame_id = 0
        while True:
            ok, image = capture.read()
            if not ok:
                break
            yield frame_id, image
            frame_id += 1
    finally:
        capture.release()


def main() -> None:
    """加载配置、预热一次并记录每帧输出；已有实验目录不可覆盖。"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="00_baseline/configs/baseline.yaml")
    parser.add_argument("--source", help="override image/video source")
    parser.add_argument("--output", help="new or empty experiment directory")
    args = parser.parse_args()
    project_root = resolve_project_root()
    data_root = resolve_data_root()
    model_root = resolve_model_root()
    results_root = resolve_results_root()

    def resolve(value):
        path = Path(value).expanduser()
        if path.is_absolute():
            return path.resolve()
        if path.parts and path.parts[0] == "06_resources":
            return (data_root / Path(*path.parts[1:])).resolve()
        if path.parts and path.parts[0] == "10_thirdparty":
            return (model_root / Path(*path.parts[1:])).resolve()
        if path.parts and path.parts[:2] == ("06_resources", "result"):
            return (results_root / Path(*path.parts[2:])).resolve()
        return (project_root / path).resolve()

    config = load_config(resolve(args.config))
    source, model = resolve(args.source or config["source"]), resolve(config["model_path"])
    for path in (source, model):
        if not path.is_file():
            raise FileNotFoundError(path)
    inference = InferenceConfig(config.get("image_size", 640), config.get("confidence", .25),
                                config.get("device", "cpu"))
    threshold = config.get("target_error_threshold", .2)
    validate_threshold(threshold)
    if not isinstance(config.get("target_class"), str) or not config["target_class"].strip():
        raise ValueError("target_class must be a nonempty string")
    annotate = config.get("save_annotated", False)
    if type(annotate) is not bool:
        raise ValueError("save_annotated must be boolean")
    # 兼容旧配置的 log_path：转为同名实验目录，不覆盖旧 CSV。
    destination = args.output or config.get("output_dir") or str(Path(config["log_path"]).with_suffix(""))
    output = prepare_output(safe_results_path(resolve(destination)))
    status = {"state": "running", "started_unix_sec": stamp(), "frame_count": 0, "error": None}
    write_json(output / "run_status.json", status)
    try:
        effective = {**config, "output_dir": str(output), "source": str(source), "model_path": str(model),
                     "image_size": inference.image_size, "confidence": inference.confidence,
                     "device": inference.device, "save_annotated": annotate, "model_warmup_frames": 1}
        effective.pop("log_path", None)
        effective.pop("annotated_output_dir", None)
        write_json(output / "config.json", provenance(effective, source, model))
        detector = YOLODetector(str(model), inference.image_size, inference.confidence,
                                inference.device, annotate=annotate)
        policy = RulePolicy(threshold)
        if annotate:
            (output / "annotated").mkdir()
        stream, writer = rows(output / "pure_python.csv", FIELDS)
        with stream, closing(iter_frames(source)) as frames:
            for frame_id, image in frames:
                if frame_id == 0:
                    detector.predict(image)
                total_start = time.perf_counter()
                capture_timestamp = stamp()
                detector_start = time.perf_counter()
                perception = detector.predict(image, frame_id, capture_timestamp)
                decision_start = time.perf_counter()
                detector_ms = (decision_start - detector_start) * 1000
                selected, state, action = process_frame(perception, config["target_class"], policy)
                decision_ms = (time.perf_counter() - decision_start) * 1000
                writer.writerow({"frame_id": frame_id, "source": str(source),
                                 "capture_timestamp": capture_timestamp,
                                 "target_visible": state.target_visible,
                                 "target_class": state.target_class or "",
                                 "target_confidence": (state.target_confidence
                                                       if state.target_confidence is not None else ""),
                                 "target_error": state.target_error if state.target_error is not None else "",
                                 "action": action, "inference_time_ms": perception.inference_time_ms,
                                 "model_call_ms": perception.inference_time_ms,
                                 "detector_call_ms": detector_ms, "decision_time_ms": decision_ms,
                                 "total_time_ms": (time.perf_counter() - total_start) * 1000,
                                 "selected_box": "" if selected is None else ",".join(str(v) for v in
                                     (selected.x1, selected.y1, selected.x2, selected.y2))})
                annotation_path = output / "annotated" / f"frame_{frame_id:06d}.jpg"
                if annotate and not cv2.imwrite(str(annotation_path), detector.last_annotated):
                    raise OSError("failed to write annotated image")
                status["frame_count"] += 1
        if not status["frame_count"]:
            raise ValueError("input contains no readable frames")
        status["state"] = "completed"
    except BaseException as exc:
        status.update(state="failed", error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        status["finished_unix_sec"] = stamp()
        write_json(output / "run_status.json", status)
    print(f"processed {status['frame_count']} frames; output: {output}")


if __name__ == "__main__":
    main()
