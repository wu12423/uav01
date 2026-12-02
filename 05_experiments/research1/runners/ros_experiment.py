"""ROS1 基线命令行入口；实现分别位于节点、管理器和统计模块。"""

import argparse
import json
from pathlib import Path
from typing import Optional

import yaml

from uav01_experiments.research1.runners.config import validate_args
from uav01_experiments.research1.runners.supervisor import run
from uav01_experiments.common.experiment_io import rows, stamp, write_json
from uav01_experiments.research1.analysis.summary import summarize
from uav01_experiments.common.paths import project_root, safe_results_path


def _load_config(path: Optional[str]) -> dict:
    """Load a ROS experiment YAML file and make its input paths project-relative."""
    if path is None:
        return {}
    config_path = Path(path).expanduser()
    if not config_path.is_absolute():
        config_path = project_root() / config_path
    with config_path.open(encoding="utf-8") as stream:
        config = yaml.safe_load(stream)
    if not isinstance(config, dict):
        raise ValueError("configuration must be a YAML mapping")
    for name in ("video", "model"):
        value = config.get(name)
        if value and not Path(value).is_absolute():
            config[name] = str((project_root() / value).resolve())
    return config


def _ros_node(name):
    """按需加载 ROS 实现，避免汇总命令依赖运行时视觉环境。"""
    from importlib import import_module

    ros_nodes = import_module("uav01_ros.nodes")
    ros_nodes.configure_runtime_io(rows, stamp, write_json)
    return getattr(ros_nodes, name)


def replay(args):
    return _ros_node("replay")(args)


def perception(args):
    return _ros_node("perception")(args)


def decision(args):
    return _ros_node("decision")(args)


def main():
    """解析子命令，并分派运行、单节点或日志汇总入口。"""
    bootstrap = argparse.ArgumentParser(add_help=False)
    bootstrap.add_argument("command", nargs="?")
    bootstrap.add_argument("--config")
    bootstrap_args, _ = bootstrap.parse_known_args()
    config = _load_config(bootstrap_args.config)
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("run", "replay", "perception", "decision"):
        p = sub.add_parser(command)
        p.add_argument("--config", help="YAML experiment configuration, relative to the project root")
        p.add_argument("--output", required=True)
        p.add_argument("--queue", type=int, default=1)
        p.add_argument("--image-pub-queue", type=int, default=None)
        p.add_argument("--image-sub-queue", type=int, default=None)
        p.add_argument("--detection-pub-queue", type=int, default=None)
        p.add_argument("--decision-sub-queue", type=int, default=None)
        p.add_argument("--decision-pub-queue", type=int, default=None)
        p.add_argument("--startup-timeout", type=float, default=90)
        if command in ("run", "replay"):
            p.add_argument("--video")
            p.add_argument("--fps", type=float, default=5)
            p.add_argument("--duration", type=float, default=None)
            p.add_argument("--loop-video", action="store_true")
        if command in ("run", "perception"):
            p.add_argument("--model")
            p.add_argument("--image-size", type=int, default=640)
            p.add_argument("--confidence", type=float, default=.25)
            p.add_argument("--device", default="cpu")
            p.add_argument("--perception-mode", choices=("legacy_sync", "fifo_worker", "latest_only"),
                           default="legacy_sync")
            p.add_argument("--scheduler-capacity", type=int, default=512)
            p.add_argument("--worker-shutdown-timeout", type=float, default=60)
            if command in ("run", "perception"):
                p.add_argument("--continue-on-scheduler-overflow", action="store_true",
                               help="diagnostic only: keep the run alive after FIFO rejects a frame")
        if command == "perception":
            p.add_argument("--video", help="video whose first frame warms up YOLO before subscribing")
        if command in ("run", "decision"):
            p.add_argument("--target-class", default="person")
            p.add_argument("--threshold", type=float, default=.2)
        if command == "run":
            p.add_argument("--drain-timeout", type=float, default=60)
            p.add_argument("--run-timeout", type=float, default=3600)
            p.add_argument("--quiet-seconds", type=float, default=2)
            p.add_argument("--resource-interval", type=float, default=1.0)
    p = sub.add_parser("summarize")
    p.add_argument("--output", required=True)
    parser.set_defaults(**config)
    args = parser.parse_args()
    # Relative output paths are always relative to the project, not to the
    # terminal's current directory.
    if not Path(args.output).is_absolute():
        args.output = str(project_root() / args.output)
    validate_args(args)
    if args.command in ("run", "replay", "perception", "decision", "summarize"):
        args.output = str(safe_results_path(args.output))
    if args.command == "run":
        run(args)
    elif args.command == "replay":
        replay(args)
    elif args.command == "perception":
        perception(args)
    elif args.command == "decision":
        decision(args)
    else:
        print(json.dumps(summarize(Path(args.output)), indent=2))


if __name__ == "__main__":
    main()
