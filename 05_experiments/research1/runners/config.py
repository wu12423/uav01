"""研究一 ROS 实验命令的参数校验。"""

from pathlib import Path

from uav01_baseline.config import InferenceConfig, validate_threshold
from uav01_baseline.validation import finite_number


def validate_args(args) -> None:
    """校验所有 CLI 子命令，并在改变子进程工作目录前规范化路径。"""
    for name in ("fps", "startup_timeout", "run_timeout", "drain_timeout", "resource_interval",
                 "worker_shutdown_timeout"):
        if hasattr(args, name):
            finite_number(name, getattr(args, name), positive=True)
    if hasattr(args, "quiet_seconds"):
        finite_number("quiet_seconds", args.quiet_seconds)
    if hasattr(args, "queue") and (type(args.queue) is not int or args.queue < 1):
        raise ValueError("queue must be a positive integer")
    for name in ("image_pub_queue", "image_sub_queue", "detection_pub_queue",
                 "decision_sub_queue", "decision_pub_queue"):
        if hasattr(args, name):
            value = getattr(args, name)
            if value is None:
                value = getattr(args, "queue", 1)
            if type(value) is not int or value < 1:
                raise ValueError(f"{name} must be a positive integer")
            setattr(args, name, value)
    if hasattr(args, "scheduler_capacity") and (
            type(args.scheduler_capacity) is not int or args.scheduler_capacity < 1):
        raise ValueError("scheduler_capacity must be a positive integer")
    if hasattr(args, "duration") and args.duration is not None:
        finite_number("duration", args.duration, positive=True)
    if getattr(args, "loop_video", False) and getattr(args, "duration", None) is None:
        raise ValueError("--loop-video requires --duration")
    if hasattr(args, "perception_mode") and args.perception_mode not in (
            "legacy_sync", "fifo_worker", "latest_only"):
        raise ValueError("perception_mode must be legacy_sync, fifo_worker, or latest_only")
    if hasattr(args, "image_size"):
        InferenceConfig(args.image_size, args.confidence, args.device)
    if hasattr(args, "threshold"):
        validate_threshold(args.threshold)
    if hasattr(args, "target_class") and not args.target_class.strip():
        raise ValueError("target_class must not be empty")
    required_inputs = {
        "run": ("video", "model"),
        "replay": ("video",),
        "perception": ("model",),
    }
    for name in ("video", "model"):
        value = getattr(args, name, None)
        if name in required_inputs.get(getattr(args, "command", None), ()) and not value:
            raise ValueError(f"--{name} is required unless supplied by --config")
        if value:
            path = Path(value).expanduser().resolve()
            if not path.is_file():
                raise FileNotFoundError(path)
            setattr(args, name, str(path))
    args.output = str(Path(args.output).expanduser().resolve())


__all__ = ["InferenceConfig", "finite_number", "validate_args", "validate_threshold"]

