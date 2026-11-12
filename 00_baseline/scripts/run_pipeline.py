"""Run the pure-Python YOLO -> state -> rule pipeline."""

import argparse
import csv
import time
from pathlib import Path

import cv2
import yaml

from ..common.messages import build_decision_state
from ..decision.rule_policy import RulePolicy
from ..perception.yolo_detector import YOLODetector

FIELDS = ["frame_id", "source", "capture_timestamp", "target_visible", "target_class",
          "target_confidence", "target_error", "action", "inference_time_ms",
          "decision_time_ms", "total_time_ms"]


def load_config(path: Path) -> dict:
    with path.open(encoding="utf-8") as stream:
        return yaml.safe_load(stream) or {}


def iter_frames(source: Path):
    image = cv2.imread(str(source))
    if image is not None:
        yield 0, image
        return
    capture = cv2.VideoCapture(str(source))
    if not capture.isOpened():
        raise ValueError(f"source is not a readable image or video: {source}")
    frame_id = 0
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        yield frame_id, frame
        frame_id += 1
    capture.release()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="00_baseline/configs/baseline.yaml")
    parser.add_argument("--source", help="override configured image/video source")
    args = parser.parse_args()
    project_root = Path(__file__).resolve().parents[2]
    config = load_config(project_root / args.config)

    def resolve(value: str) -> Path:
        path = Path(value).expanduser()
        return path if path.is_absolute() else project_root / path

    source = resolve(args.source or config["source"])
    if not source.is_file():
        raise FileNotFoundError(f"input source not found: {source}")
    detector = YOLODetector(str(resolve(config["model_path"])), config.get("image_size", 640),
                            config.get("confidence", 0.25), config.get("device", "cpu"))
    policy = RulePolicy(config.get("target_error_threshold", 0.2))
    log_path = resolve(config["log_path"])
    log_path.parent.mkdir(parents=True, exist_ok=True)
    output_dir = resolve(config.get("annotated_output_dir", "06_resources/results/baseline/annotated"))
    if config.get("save_annotated", False):
        output_dir.mkdir(parents=True, exist_ok=True)

    with log_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        for frame_id, image in iter_frames(source):
            total_start = time.perf_counter()
            capture_timestamp = time.time()
            perception = detector.predict(image, frame_id, capture_timestamp)
            decision_start = time.perf_counter()
            state = build_decision_state(perception, config["target_class"])
            action = policy.predict(state)
            decision_ms = (time.perf_counter() - decision_start) * 1000.0
            total_ms = (time.perf_counter() - total_start) * 1000.0
            print(f"frame={frame_id} visible={state.target_visible} error={state.target_error} action={action}")
            writer.writerow({"frame_id": frame_id, "source": str(source), "capture_timestamp": capture_timestamp,
                             "target_visible": state.target_visible, "target_class": state.target_class or "",
                             "target_confidence": state.target_confidence if state.target_confidence is not None else "",
                             "target_error": state.target_error if state.target_error is not None else "",
                             "action": action, "inference_time_ms": perception.inference_time_ms,
                             "decision_time_ms": decision_ms, "total_time_ms": total_ms})
            if config.get("save_annotated", False):
                annotated = detector.last_annotated if detector.last_annotated is not None else image
                cv2.imwrite(str(output_dir / f"frame_{frame_id:06d}.jpg"), annotated)


if __name__ == "__main__":
    main()
