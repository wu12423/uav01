"""实验文件、时间戳和可复现信息的共用工具。"""

import csv
import hashlib
import importlib.metadata
import json
import os
import sys
import time
from pathlib import Path

from uav01_experiments.common.paths import project_root


def stamp() -> float:
    """返回单机 Unix 时间；持续时间与超时另用单调时钟。"""
    return time.time_ns() / 1e9


def write_json(path: Path, data: dict) -> None:
    """原子替换 JSON，防止监控进程读到只写了一半的状态。"""
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                         encoding="utf-8")
    temporary.replace(path)


def rows(path: Path, fields, buffering=1):
    """独占创建 CSV 并返回流与 DictWriter；已有文件不会被覆盖。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = path.open("x", newline="", encoding="utf-8", buffering=buffering)
    writer = csv.DictWriter(stream, fieldnames=fields)
    writer.writeheader()
    return stream, writer


def prepare_output(path: Path) -> Path:
    """建立空实验目录并独占占用；后续重跑须使用其他目录。"""
    path = path.expanduser().resolve()
    if path.exists() and (not path.is_dir() or any(path.iterdir())):
        raise FileExistsError(f"output directory is not empty: {path}")
    path.mkdir(parents=True, exist_ok=True)
    with (path / ".run_claim").open("x", encoding="utf-8") as stream:
        stream.write(str(os.getpid()))
    return path


def sha256(path: Path) -> str:
    """分块计算文件内容哈希。"""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def provenance(config: dict, source: Path, model: Path) -> dict:
    """保存实际参数、输入哈希、依赖版本以及当前工程源码哈希。"""
    versions = {}
    for name in ("ultralytics", "numpy", "opencv-python", "torch"):
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    base = project_root()
    code_roots = [base / "00_baseline", base / "01_collaboration",
                  base / "04_ros1_ws" / "src", base / "05_experiments",
                  base / "07_scripts"]
    code_files = sorted({p for root in code_roots if root.exists() for p in root.rglob("*.py")
                         if "__pycache__" not in p.parts})
    return {**config, "schema_version": 2, "python": sys.executable,
            "clock": "CLOCK_MONOTONIC for durations and cross-process event intervals; Unix wall time auxiliary on one host",
            "ros_distro": os.environ.get("ROS_DISTRO"), "runtime_versions": versions,
            "source": str(source), "model": str(model),
            "source_sha256": sha256(source), "model_sha256": sha256(model),
            "code_sha256": {str(p.relative_to(base)): sha256(p) for p in code_files}}


__all__ = ["prepare_output", "provenance", "rows", "sha256", "stamp", "write_json"]

