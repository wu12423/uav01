"""按固定间隔记录研究一 ROS 子进程的 CPU 与常驻内存。"""

import csv
import os
import threading
import time
from pathlib import Path

from uav01_baseline.validation import finite_number


def _process_usage(pid):
    """读取进程累计 CPU tick 和常驻内存字节；进程已退出时返回 ``None``。"""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
        fields = stat[stat.rfind(")") + 2:].split()
        ticks = int(fields[11]) + int(fields[12])
        status = Path(f"/proc/{pid}/status").read_text()
        rss_kb = next(int(line.split()[1]) for line in status.splitlines()
                      if line.startswith("VmRSS:"))
        return ticks, rss_kb * 1024
    except (FileNotFoundError, ProcessLookupError, ValueError, StopIteration):
        return None


class ResourceMonitor:
    """记录指定 ROS 进程的 CPU 百分比和 RSS，不含子进程或 GPU。"""

    def __init__(self, path, processes, interval):
        self.path = Path(path)
        self.processes = processes
        self.interval = interval
        finite_number("resource interval", interval, positive=True)
        self.error = None
        self.sample_count = 0
        self.unavailable_count = 0
        self.started = False
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._guarded_sample, daemon=True)

    def start(self):
        self.thread.start()
        self.started = True

    def stop(self):
        self.stop_event.set()
        if not self.started:
            return
        self.thread.join(timeout=5)
        if self.thread.is_alive():
            self.error = "resource monitor did not stop within 5 seconds"

    def status(self):
        return {"error": self.error, "sample_count": self.sample_count,
                "unavailable_count": self.unavailable_count, "alive": self.thread.is_alive()}

    def _guarded_sample(self):
        try:
            self._sample()
        except Exception as exc:
            self.error = f"{type(exc).__name__}: {exc}"

    def _sample(self):
        ticks_per_sec = os.sysconf("SC_CLK_TCK")
        previous = {}
        with self.path.open("x", newline="", encoding="utf-8", buffering=1) as stream:
            writer = csv.DictWriter(stream, fieldnames=["time_unix_sec", "interval_start_unix_sec",
                "interval_sec", "role", "pid", "sample_status", "cpu_percent_one_core", "rss_mb"])
            writer.writeheader()
            while not self.stop_event.is_set():
                now_wall = time.time_ns() / 1e9
                now_mono = time.monotonic()
                for role, process in self.processes.items():
                    usage = _process_usage(process.pid) if process.poll() is None else None
                    if usage is None:
                        self.unavailable_count += 1
                        previous.pop(role, None)
                        writer.writerow({"time_unix_sec": now_wall, "role": role, "pid": process.pid,
                                         "sample_status": "unavailable"})
                        continue
                    ticks, rss = usage
                    old = previous.get(role)
                    cpu = (100 * (ticks - old[0]) / ticks_per_sec / (now_mono - old[1])
                           if old and now_mono > old[1] else "")
                    writer.writerow({"time_unix_sec": now_wall, "role": role, "pid": process.pid,
                                     "interval_start_unix_sec": old[2] if old else "",
                                     "interval_sec": now_mono - old[1] if old else "",
                                     "sample_status": "ok" if old else "initial",
                                     "cpu_percent_one_core": cpu, "rss_mb": rss / (1024 * 1024)})
                    self.sample_count += 1
                    previous[role] = ticks, now_mono, now_wall
                self.stop_event.wait(self.interval)


__all__ = ["ResourceMonitor"]

