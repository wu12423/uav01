"""监督三个 ROS 子进程，可靠记录成功、超时、故障与清理结果。"""

import csv
import io
import json
import signal
import subprocess
import sys
import time
from pathlib import Path

from uav01_experiments.research1.runners.config import validate_args
from uav01_experiments.common.experiment_io import prepare_output, provenance, stamp, write_json
from uav01_experiments.research1.runners.resource_monitor import ResourceMonitor
from uav01_experiments.research1.analysis.summary import summarize

from uav01_experiments.common.paths import project_root, safe_results_path

ROOT = project_root()


def stop_processes(processes, timeout=5.0):
    """分阶段停止全部进程；单个进程清理失败不会阻止其余进程被处理。"""
    errors = []
    for method in ("interrupt", "terminate", "kill"):
        for role, process in processes.items():
            try:
                if process.poll() is None:
                    if method == "interrupt":
                        process.send_signal(signal.SIGINT)
                    else:
                        getattr(process, method)()
            except (OSError, ProcessLookupError) as exc:
                errors.append(f"{role} {method}: {exc}")
        deadline = time.monotonic() + timeout
        for process in processes.values():
            try:
                process.wait(timeout=max(0, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                pass
            except OSError as exc:
                errors.append(str(exc))
        if all(p.poll() is not None for p in processes.values()):
            break
    for role, process in processes.items():
        if process.poll() is None:
            errors.append(f"{role} still alive after kill")
    return errors


def check_health(processes, monitor, output):
    """回放期间及排空期间都检查工作节点与采样线程。"""
    if monitor.error:
        raise RuntimeError(f"resource monitor failed: {monitor.error}")
    for role in ("perception", "decision"):
        if (output / f"{role}_error.json").exists():
            raise RuntimeError(f"{role} callback failed; see {role}_error.json")
        code = processes[role].poll()
        if code is not None:
            raise RuntimeError(f"{role} exited unexpectedly with code {code}")


def last_decision_id(path):
    """只读取日志尾部的完整行，避免反复扫描长实验的全部 CSV。"""
    if not path.exists():
        return None
    with path.open("rb") as stream:
        stream.seek(0, 2)
        size = stream.tell()
        stream.seek(max(0, size - 4096))
        parts = stream.read().split(b"\n")
    # 最后一个元素可能是正在写的残行，无论是否为空都跳过。
    for line in reversed(parts[1:-1] if size > 4096 else parts[:-1]):
        first = line.split(b",", 1)[0]
        if first.isdigit():
            return int(first)
    return None


def supervise(args, processes, monitor, output):
    """监督启动、回放与排空，并检测单机墙上时钟的大幅跳变。"""
    began = time.monotonic()
    wall_anchor = stamp()
    started_at = None
    state_path = output / "replay_state.json"

    def health():
        check_health(processes, monitor, output)
        if abs((stamp() - wall_anchor) - (time.monotonic() - began)) > .1:
            raise RuntimeError("wall clock jumped by more than 100 ms")

    while True:
        health()
        state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
        now = time.monotonic()
        if state and started_at is None:
            started_at = now
        code = processes["replay"].poll()
        if code is not None:
            if code != 0 or state.get("status") != "complete":
                raise RuntimeError(f"replay failed with code {code}; see replay.log")
            break
        if started_at is None and now - began > args.startup_timeout:
            raise TimeoutError("experiment startup timed out")
        if started_at is not None and now - started_at > args.run_timeout:
            raise TimeoutError("experiment runtime exceeded run-timeout")
        time.sleep(.05)

    last = state["last_published_frame_id"]
    deadline = time.monotonic() + args.drain_timeout
    quiet_since = None
    previous_signature = None
    while True:
        health()
        if getattr(args, "perception_mode", "legacy_sync") in ("fifo_worker", "latest_only"):
            scheduler_path = output / "scheduler_events.csv"
            decision_path = output / "decisions.csv"
            event = None
            if scheduler_path.exists():
                try:
                    with scheduler_path.open("rb") as stream:
                        header = stream.readline().decode("utf-8").rstrip("\r\n")
                        stream.seek(0, 2)
                        size = stream.tell()
                        stream.seek(max(0, size - 2048))
                        lines = stream.read().splitlines()
                    if lines:
                        last_line = lines[-1].decode("utf-8")
                        event = next(csv.DictReader(io.StringIO(header + "\n" + last_line)), None)
                except (OSError, UnicodeDecodeError, csv.Error):
                    event = None
            signature = (scheduler_path.stat().st_size if scheduler_path.exists() else 0,
                         scheduler_path.stat().st_mtime_ns if scheduler_path.exists() else 0,
                         decision_path.stat().st_size if decision_path.exists() else 0,
                         decision_path.stat().st_mtime_ns if decision_path.exists() else 0)
            idle = (event is not None and event.get("event") in ("task_complete", "latest_task_complete") and
                    event.get("queue_depth") == "0")
            if idle and signature == previous_signature:
                quiet_since = time.monotonic() if quiet_since is None else quiet_since
                if time.monotonic() - quiet_since >= args.quiet_seconds:
                    return {**state, "last_frame_decided": last is None or
                            last_decision_id(decision_path) == last,
                            "drain_timed_out": False, "scheduler_drained": True}
            else:
                quiet_since = None
            previous_signature = signature
            if time.monotonic() >= deadline:
                raise TimeoutError("drain timed out while waiting for scheduler worker and decision outputs")
            time.sleep(.05)
            continue
        complete = last is None or last_decision_id(output / "decisions.csv") == last
        if complete:
            quiet_since = time.monotonic() if quiet_since is None else quiet_since
            if time.monotonic() - quiet_since >= args.quiet_seconds:
                return {**state, "last_frame_decided": True, "drain_timed_out": False}
        elif time.monotonic() >= deadline:
            raise TimeoutError("drain timed out before last frame decision")
        time.sleep(.05)


def run(args):
    """运行固定链路并保证退出状态与部分原始日志可追溯。

    :param args: 命令行配置；路径在启动前转为绝对路径。
    :raises RuntimeError: 运行、监控、清理或日志校验失败。
    """
    validate_args(args)
    output = prepare_output(safe_results_path(Path(args.output)))
    processes, logs = {}, {}
    monitor = None
    status = {"state": "starting", "started_unix_sec": stamp(), "error": None,
              "last_frame_decided": False, "drain_timed_out": False}
    write_json(output / "run_status.json", status)
    failure = None
    try:
        write_json(output / "config.json", provenance(
            {k: v for k, v in vars(args).items() if k != "command"}, Path(args.video), Path(args.model)))
        import rosgraph
        if not rosgraph.is_master_online():
            raise RuntimeError("ROS master unavailable; start roscore in a ROS Noetic shell")
        base = [sys.executable, "-m", "uav01_experiments.research1.runners.ros_experiment"]
        shared = ["--output", str(output), "--queue", str(args.queue),
                  "--image-pub-queue", str(args.image_pub_queue),
                  "--image-sub-queue", str(args.image_sub_queue),
                  "--detection-pub-queue", str(args.detection_pub_queue),
                  "--decision-sub-queue", str(args.decision_sub_queue),
                  "--decision-pub-queue", str(args.decision_pub_queue),
                  "--startup-timeout", str(args.startup_timeout)]
        commands = {
            "decision": ["--target-class", args.target_class, "--threshold", str(args.threshold)],
            "perception": ["--model", args.model, "--image-size", str(args.image_size),
                           "--confidence", str(args.confidence), "--device", args.device,
                           "--video", args.video, "--perception-mode", args.perception_mode,
                           "--scheduler-capacity", str(args.scheduler_capacity),
                           "--worker-shutdown-timeout", str(args.worker_shutdown_timeout)],
            "replay": ["--video", args.video, "--fps", str(args.fps)]}
        if getattr(args, "continue_on_scheduler_overflow", False):
            commands["perception"].append("--continue-on-scheduler-overflow")
        if args.duration is not None:
            commands["replay"] += ["--duration", str(args.duration)]
        if args.loop_video:
            commands["replay"].append("--loop-video")
        for role, extra in commands.items():
            logs[role] = (output / f"{role}.log").open("x", encoding="utf-8")
            processes[role] = subprocess.Popen(base + [role] + shared + extra, cwd=ROOT,
                                                stdout=logs[role], stderr=subprocess.STDOUT)
        monitor = ResourceMonitor(output / "resources.csv", processes, args.resource_interval)
        monitor.start()
        status["state"] = "running"
        write_json(output / "run_status.json", status)
        status.update(supervise(args, processes, monitor, output))
        status["state"] = "completed"
    except BaseException as exc:
        failure = exc
        status.update(state="failed", error=f"{type(exc).__name__}: {exc}",
                      drain_timed_out="drain timed out" in str(exc))
    finally:
        cleanup_errors = stop_processes(processes, timeout=getattr(args, "worker_shutdown_timeout", 5.0))
        if monitor is not None:
            monitor.stop()
            write_json(output / "resource_status.json", monitor.status())
            if monitor.error:
                cleanup_errors.append(monitor.error)
        for stream in logs.values():
            stream.close()
        status.update(finished_unix_sec=stamp(), exit_codes={r: p.poll() for r, p in processes.items()},
                      cleanup_errors=cleanup_errors)
        if cleanup_errors:
            status["state"] = "failed"
            if failure is None:
                failure = RuntimeError("; ".join(cleanup_errors))
                status["error"] = str(failure)
        write_json(output / "run_status.json", status)
    if all((output / name).exists() for name in ("inputs.csv", "perception.csv", "decisions.csv")):
        try:
            result = summarize(output)
            result["run_state"] = status["state"]
            result["comparison_eligible"] = status["state"] == "completed"
            write_json(output / "summary.json", result)
            print(json.dumps(result, indent=2))
        except Exception as exc:
            status.update(state="failed", summary_error=f"{type(exc).__name__}: {exc}")
            write_json(output / "run_status.json", status)
            if failure is None:
                failure = exc
    if failure is not None:
        raise failure
