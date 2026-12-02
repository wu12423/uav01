"""校验原始日志并生成按源帧关联的实验统计，不依赖推理后端。"""

import csv
import json
import math
from pathlib import Path

from uav01_experiments.common.experiment_io import write_json
from uav01_experiments.research1.analysis.metrics import aoi_metrics, percentile

INPUT_TIMES = ["inject_time_unix_sec", "publish_time_unix_sec"]
PERCEPTION_TIMES = ["receive_time_unix_sec", "inference_start_unix_sec",
                    "inference_end_unix_sec", "perception_publish_time_unix_sec"]
DECISION_TIMES = ["decision_receive_time_unix_sec", "decision_output_time_unix_sec"]
INPUT_MONO = ["inject_monotonic_ns", "publish_monotonic_ns"]
PERCEPTION_MONO = ["receive_monotonic_ns", "image_conversion_complete_monotonic_ns",
                   "inference_start_monotonic_ns", "yolo_start_monotonic_ns",
                   "yolo_end_monotonic_ns", "inference_end_monotonic_ns",
                   "perception_publish_call_monotonic_ns", "perception_publish_complete_monotonic_ns",
                   "callback_complete_monotonic_ns"]
DECISION_MONO = ["decision_receive_monotonic_ns", "decision_output_monotonic_ns",
                 "decision_publish_call_monotonic_ns", "decision_publish_complete_monotonic_ns",
                 "decision_callback_complete_monotonic_ns"]


def read_rows(path: Path):
    """读取 CSV；保留空表的表头供校验。"""
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        values = list(reader)
        return values, reader.fieldnames or []


def validate_logs(inputs, perceptions, decisions):
    """拒绝重复/未知源帧、无效数值、跨阶段时间倒序和不完整关联。"""
    errors = []
    maps = []
    for name, values, times in (("inputs", inputs, INPUT_TIMES),
                                ("perception", perceptions, PERCEPTION_TIMES),
                                ("decisions", decisions, DECISION_TIMES)):
        index = {}
        for row_number, row in enumerate(values, 2):
            try:
                fid = int(row["frame_id"])
                if fid < 0 or str(fid) != row["frame_id"]:
                    raise ValueError("invalid frame_id")
                if fid in index:
                    raise ValueError(f"duplicate frame_id {fid}")
                timestamps = [float(row[key]) for key in times]
                if any(not math.isfinite(t) or t < 0 for t in timestamps):
                    raise ValueError("nonfinite or negative timestamp")
                if timestamps != sorted(timestamps):
                    raise ValueError("timestamps out of order")
                mono_fields = {"inputs": INPUT_MONO, "perception": PERCEPTION_MONO,
                               "decisions": DECISION_MONO}[name]
                present_mono = [key for key in mono_fields if row.get(key) not in (None, "")]
                if present_mono and len(present_mono) != len(mono_fields):
                    raise ValueError("incomplete monotonic timestamp set")
                mono_values = [int(row[key]) for key in mono_fields] if present_mono else []
                if any(value < 0 for value in mono_values) or mono_values != sorted(mono_values):
                    raise ValueError("invalid or out-of-order monotonic timestamps")
                for key in ("video_time_sec", "target_error", "model_call_ms", "detector_call_ms"):
                    if row.get(key) not in (None, "") and not math.isfinite(float(row[key])):
                        raise ValueError(f"nonfinite {key}")
                    if key.endswith("_ms") and row.get(key) not in (None, "") and float(row[key]) < 0:
                        raise ValueError(f"negative {key}")
                for key in ("publish_jitter_ms",):
                    if row.get(key) not in (None, "") and not math.isfinite(float(row[key])):
                        raise ValueError(f"nonfinite {key}")
                for key in ("scheduled_monotonic_ns", "publish_call_monotonic_ns"):
                    if row.get(key) not in (None, "") and int(row[key]) < 0:
                        raise ValueError(f"negative {key}")
                for key in ("video_loop_index", "source_frame_index"):
                    if row.get(key) not in (None, "") and int(row[key]) < 0:
                        raise ValueError(f"negative {key}")
                if name == "perception" and int(row["detection_count"]) < 0:
                    raise ValueError("negative detection_count")
                if name == "decisions" and row["status"] not in {
                    "no_target", "target_center", "target_offset"
                }:
                    raise ValueError("invalid decision status")
                if name == "decisions":
                    if row.get("action") not in ("LEFT", "HOLD", "RIGHT"):
                        raise ValueError("invalid action")
                    visible = row.get("target_visible", "").lower()
                    if (visible not in ("true", "false") or
                            (visible == "true") != (row["status"] != "no_target")):
                        raise ValueError("inconsistent target visibility/status")
                    if row["status"] in ("no_target", "target_center") and row["action"] != "HOLD":
                        raise ValueError("inconsistent action/status")
                index[fid] = row
            except (KeyError, ValueError, TypeError) as exc:
                errors.append(f"{name}:{row_number}: {exc}")
        maps.append(index)
    imap, pmap, dmap = maps
    for key in INPUT_TIMES:
        ordered = [float(r[key]) for r in imap.values()]
        if ordered != sorted(ordered):
            errors.append(f"inputs: {key} clock moved backwards")
    for fid, row in pmap.items():
        if fid not in imap:
            errors.append(f"perception: unknown frame_id {fid}")
        elif float(row[PERCEPTION_TIMES[0]]) < float(imap[fid][INPUT_TIMES[-1]]):
            errors.append(f"perception: frame {fid} received before publish")
        elif row.get("receive_monotonic_ns") and imap[fid].get("inject_monotonic_ns"):
            if int(row["receive_monotonic_ns"]) < int(imap[fid]["inject_monotonic_ns"]):
                errors.append(f"perception: frame {fid} monotonic receive before injection")
    for fid, row in dmap.items():
        if fid not in imap or fid not in pmap:
            errors.append(f"decisions: unknown input/perception frame_id {fid}")
        elif float(row[DECISION_TIMES[0]]) < float(pmap[fid][PERCEPTION_TIMES[-1]]):
            errors.append(f"decisions: frame {fid} received before perception publish")
        elif (row.get("decision_receive_monotonic_ns") and
              pmap[fid].get("perception_publish_call_monotonic_ns")):
            if int(row["decision_receive_monotonic_ns"]) < int(pmap[fid]["perception_publish_call_monotonic_ns"]):
                errors.append(f"decisions: frame {fid} monotonic receive before perception publish")
    return errors, maps


def resource_summary(path, start, end):
    """按完整采样区间区分启动、正式观察、排空和跨边界样本。

    跨边界区间无法准确拆分 CPU 时间，单独报告而不插值进入正式统计。
    """
    if not path.exists():
        return {"status": "not_recorded"}
    samples, _ = read_rows(path)
    groups = {}
    unavailable = 0
    for row in samples:
        if row.get("sample_status") != "ok" or not row.get("interval_start_unix_sec"):
            unavailable += 1
            continue
        left, right = float(row["interval_start_unix_sec"]), float(row["time_unix_sec"])
        if start is None or end is None:
            phase = "unclassified"
        elif right <= start:
            phase = "startup"
        elif left >= end:
            phase = "drain"
        elif left >= start and right <= end:
            phase = "active"
        else:
            phase = "boundary"
        groups.setdefault(row["role"], {}).setdefault(phase, []).append(row)
    result = {}
    for role in sorted({r["role"] for r in samples}):
        phases = groups.get(role, {})
        result[role] = {}
        for phase, values in phases.items():
            duration = sum(float(r["interval_sec"]) for r in values)
            cpu_total = sum(float(r["cpu_percent_one_core"]) * float(r["interval_sec"])
                            for r in values)
            coverage = (min(1.0, duration / (end - start))
                        if phase == "active" and start is not None and end > start else None)
            result[role][phase] = {
                "sample_count": len(values), "sampled_duration_sec": duration,
                "cpu_one_core_time_mean_percent": cpu_total / duration if duration > 0 else None,
                "rss_peak_mb": max(float(r["rss_mb"]) for r in values),
                "observation_coverage_ratio": coverage}
        if start is not None and end > start and "active" not in result[role]:
            result[role]["active"] = {"sample_count": 0, "sampled_duration_sec": 0,
                                      "cpu_one_core_time_mean_percent": None, "rss_peak_mb": None,
                                      "observation_coverage_ratio": 0}
    return {"status": "recorded", "unavailable_or_initial_samples": unavailable, "by_role_and_phase": result}


def observation_window(output, imap, dmap):
    """新实验使用回放定义的窗口；历史日志回退时明确标记不可直接比较。"""
    path = output / "replay_state.json"
    if path.exists():
        state = json.loads(path.read_text(encoding="utf-8"))
        if state.get("status") != "complete":
            raise ValueError("replay observation window incomplete")
        start, end = state.get("observation_start_unix_sec"), state.get("observation_end_unix_sec")
        if not imap:
            if start is not None or end is not None:
                raise ValueError("empty input must have an empty observation window")
            return None, None, "replay_window"
        if not isinstance(start, (int, float)) or not isinstance(end, (int, float)):
            raise ValueError("missing observation boundaries")
        if not math.isfinite(start) or not math.isfinite(end) or end <= start:
            raise ValueError("invalid replay observation window")
        if any(float(r[INPUT_TIMES[0]]) < start or float(r[INPUT_TIMES[-1]]) > end for r in imap.values()):
            raise ValueError("published input outside observation window")
        return start, end, "replay_window"
    config_path = output / "config.json"
    if config_path.exists() and json.loads(config_path.read_text()).get("schema_version") == 2:
        raise ValueError("schema v2 experiment requires replay_state.json")
    if not imap:
        return None, None, "legacy_event_bounds"
    start = float(next(iter(imap.values()))[INPUT_TIMES[0]])
    end = max([float(r[INPUT_TIMES[-1]]) for r in imap.values()] +
              [float(r[DECISION_TIMES[-1]]) for r in dmap.values()])
    return start, end, "legacy_event_bounds"


def detection_handoff(output, imap, dmap):
    """Build an independent publish-to-decision callback ledger when available."""
    publish_path = output / "detection_publish_events.csv"
    receive_path = output / "detection_received.csv"
    if not publish_path.exists() or not receive_path.exists():
        return None
    publish_rows, _ = read_rows(publish_path)
    receive_rows, _ = read_rows(receive_path)
    calls, returns = {}, {}
    for row in publish_rows:
        fid = int(row["frame_id"])
        target = calls if row["event"] == "publish_call" else returns
        target[fid] = int(row["time_monotonic_ns"])
    entries = [row for row in receive_rows if row.get("event") == "callback_entry"]
    exits = [row for row in receive_rows if row.get("event") == "callback_exit"]
    exit_by_id = {int(row["frame_id"]): row for row in exits
                  if row.get("frame_id") not in (None, "")}
    completed_ids = {int(row["frame_id"]) for row in read_rows(output / "perception.csv")[0]}
    frame_rows = []
    for fid, source in imap.items():
        received = exit_by_id.get(fid, {})
        entry_ns = int(received["callback_entry_monotonic_ns"]) if received else None
        publish_ns = calls.get(fid)
        capture_ns = int(source["inject_monotonic_ns"]) if source.get("inject_monotonic_ns") else None
        frame_rows.append({
            "frame_id": fid,
            "perception_completed": fid in completed_ids,
            "detection_publish_called": fid in calls,
            "detection_publish_returned": fid in returns,
            "decision_callback_entered": bool(received),
            "message_parsed": received.get("parse_status") == "success",
            "decision_completed": fid in dmap,
            "publish_to_callback_wait_ms": ((entry_ns - publish_ns) / 1e6
                                             if entry_ns is not None and publish_ns is not None else ""),
            "decision_aoi_at_callback_entry_ms": (
                (entry_ns - capture_ns) / 1e6
                if entry_ns is not None and capture_ns is not None else ""),
            "callback_duration_ms": received.get("callback_duration_ms", ""),
            "parse_status": received.get("parse_status", "not_entered"),
            "decision_status": received.get("decision_status", "not_entered"),
            "exception_type": received.get("exception_type", ""),
            "exception_message": received.get("exception_message", "")})
    parsed = [row for row in exits if row.get("parse_status") == "success"]
    wait_ms = [float(row["publish_to_callback_wait_ms"]) for row in frame_rows
               if row["publish_to_callback_wait_ms"] != ""]
    aoi_ms = [float(row["decision_aoi_at_callback_entry_ms"]) for row in frame_rows
              if row["decision_aoi_at_callback_entry_ms"] != ""]
    callback_ms = [float(row["callback_duration_ms"]) for row in exits
                   if row.get("callback_duration_ms") not in (None, "")]
    return {
        "frame_rows": frame_rows,
        "counts": {
            "detection_publish_call_count": len(calls),
            "detection_publish_return_count": len(returns),
            "decision_callback_entry_count": len(entries),
            "decision_callback_exit_count": len(exits),
            "detection_json_parse_success_count": len(parsed),
            "decision_completed_count": len(dmap),
            "published_without_correlated_callback_exit_count": len(set(calls) - set(exit_by_id)),
            "callback_without_parse_success_count": len(exits) - len(parsed),
            "callback_without_decision_count": len(exits) - len(dmap)},
        "publish_to_callback_wait_p50_ms": percentile(wait_ms, .5),
        "publish_to_callback_wait_p95_ms": percentile(wait_ms, .95),
        "decision_aoi_at_callback_entry_p50_ms": percentile(aoi_ms, .5),
        "decision_aoi_at_callback_entry_p95_ms": percentile(aoi_ms, .95),
        "decision_callback_duration_p50_ms": percentile(callback_ms, .5),
        "decision_callback_duration_p95_ms": percentile(callback_ms, .95)}


def _event_map(path):
    if not path.exists():
        return {}
    rows, _ = read_rows(path)
    result = {}
    for row in rows:
        fid = int(row["frame_id"])
        if fid in result:
            raise ValueError(f"duplicate frame_id {fid} in {path.name}")
        result[fid] = row
    return result


def scheduler_events(path):
    """读取并按 frame_id 聚合应用 FIFO 事件；历史运行可没有该文件。"""
    if not path.exists():
        return [], {}
    values, _ = read_rows(path)
    grouped = {}
    errors = []
    allowed = {"scheduler_arrival", "enqueue", "dequeue", "inference_start", "inference_end",
               "perception_publish", "task_complete", "processing_error", "queue_overflow",
               "not_accepting", "latest_enqueue", "latest_replace_old", "latest_dequeue",
               "latest_task_complete"}
    for row_number, row in enumerate(values, 2):
        try:
            if row.get("event") not in allowed:
                raise ValueError(f"unknown event {row.get('event')!r}")
            fid = int(row["frame_id"])
            mono_ns = int(row["time_monotonic_ns"])
            if fid < 0 or mono_ns < 0:
                raise ValueError("negative frame or monotonic timestamp")
            if row.get("queue_depth") not in (None, "") and int(row["queue_depth"]) < 0:
                raise ValueError("negative queue depth")
            if row.get("max_queue_depth") not in (None, "") and int(row["max_queue_depth"]) < 0:
                raise ValueError("negative maximum queue depth")
            frame_events = grouped.setdefault(fid, {})
            frame_events[row["event"]] = row
            aliases = {"latest_enqueue": "enqueue", "latest_dequeue": "dequeue",
                       "latest_task_complete": "task_complete"}
            if row["event"] in aliases:
                frame_events[aliases[row["event"]]] = row
        except (KeyError, ValueError, TypeError) as exc:
            errors.append(f"scheduler_events:{row_number}: {exc}")
    for fid, events in grouped.items():
        ordered = [events[name] for name in ("scheduler_arrival", "enqueue", "dequeue",
                                             "inference_start", "inference_end", "perception_publish")
                   if name in events]
        times = [int(row["time_monotonic_ns"]) for row in ordered]
        if times != sorted(times):
            errors.append(f"scheduler_events: frame {fid} event timestamps out of order")
    return errors, grouped


def write_markdown_report(output, summary):
    """由汇总 JSON 生成可复核的 E0 Markdown 报告。"""
    config_path = output / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}

    def fmt(key, suffix=""):
        value = summary.get(key)
        return "不可计算（日志字段缺失或无样本）" if value is None else f"{value:.3f}{suffix}"

    lines = ["# ROS1 Baseline E0 实验报告", "", f"- 输出目录：`{output}`",
             f"- 运行状态：`{summary.get('run_state', 'unknown')}`",
             f"- 时间基准：`{summary.get('measurement_clock', 'legacy wall clock')}`",
             f"- 输入注入时间口径：本轮注入时间；不是视频采集时间。", "",
             "## 实验配置", "",
             f"- 输入视频：`{config.get('video', config.get('source', '未记录'))}`",
             f"- 模型：`{config.get('model', '未记录')}`",
             f"- 输入回放 FPS：`{config.get('fps', '未记录')}`；ROS queue_size：`{config.get('queue', '未记录')}`",
             f"- 感知模式：`{config.get('perception_mode', 'legacy/未记录')}`；ROS 图像 pub/sub、检测 pub、决策 sub/pub 队列：`{config.get('image_pub_queue', '未记录')}/{config.get('image_sub_queue', '未记录')}/{config.get('detection_pub_queue', '未记录')}/{config.get('decision_sub_queue', '未记录')}/{config.get('decision_pub_queue', '未记录')}`",
             f"- 应用 FIFO 容量：`{config.get('scheduler_capacity', '不适用')}`；固定时长：`{config.get('duration', '未指定')}`；视频循环：`{config.get('loop_video', False)}`",
             f"- 图像尺寸：`{config.get('image_size', '未记录')}`；设备：`{config.get('device', '未记录')}`；置信度：`{config.get('confidence', '未记录')}`",
             f"- 配置及来源/模型哈希：[`config.json`](./config.json)", "",
             "## 测量结果", "",
             f"- 输入速率：{fmt('input_fps', ' FPS')}",
             f"- 决策输出速率：{fmt('decision_fps', ' FPS')}",
             f"- 活动窗口有效决策输出：{summary.get('decision_count_in_window', '不可用')} 帧；窗口内输出率：{fmt('effective_decision_fps', ' FPS')}；排空阶段输出：{summary.get('drain_decision_count', '不可用')} 帧",
             f"- 活动输入未在窗口内产生决策：{summary.get('active_input_without_in_window_decision_count', '不可用')} 帧（{fmt('active_input_without_in_window_decision_ratio')})",
             f"- 发布抖动 P50/P95/Peak：{fmt('publish_jitter_p50_ms', ' ms')} / {fmt('publish_jitter_p95_ms', ' ms')} / {fmt('publish_jitter_peak_ms', ' ms')}",
             f"- 感知服务时间 P50/P95：{fmt('perception_service_p50_ms', ' ms')} / {fmt('perception_service_p95_ms', ' ms')}",
             f"- YOLO API 时间 P50/P95：{fmt('yolo_api_time_p50_ms', ' ms')} / {fmt('yolo_api_time_p95_ms', ' ms')}",
             f"- 决策执行时间 P50/P95：{fmt('decision_execution_p50_ms', ' ms')} / {fmt('decision_execution_p95_ms', ' ms')}",
             f"- 注入至决策就绪延迟 P50/P95：{fmt('end_to_end_latency_p50_ms', ' ms')} / {fmt('end_to_end_latency_p95_ms', ' ms')}",
             f"- 逐帧决策 AoI P50/P95：{fmt('decision_age_p50_ms', ' ms')} / {fmt('decision_age_p95_ms', ' ms')}",
             f"- 时间加权 AoI 平均/P95/Peak：{fmt('aoi_time_mean_ms', ' ms')} / {fmt('aoi_time_p95_ms', ' ms')} / {fmt('aoi_peak_ms', ' ms')}", "",
             "## 帧完整性", "",
             f"- 输入帧：{summary.get('input_count', 0)}",
             f"- 到达感知节点：{summary.get('perception_received_count', '不可用')}",
             f"- 完成感知：{summary.get('perception_completed_count', 0)}",
             f"- 完成决策：{summary.get('decision_count', 0)}",
             f"- 检测交接 publish call/return：{summary.get('detection_handoff', {}).get('counts', {}).get('detection_publish_call_count', '不可用')} / {summary.get('detection_handoff', {}).get('counts', {}).get('detection_publish_return_count', '不可用')}",
             f"- 决策 callback 入口/解析成功：{summary.get('detection_handoff', {}).get('counts', {}).get('decision_callback_entry_count', '不可用')} / {summary.get('detection_handoff', {}).get('counts', {}).get('detection_json_parse_success_count', '不可用')}",
             f"- 发布至 callback 等待 P50/P95：{summary.get('detection_handoff', {}).get('publish_to_callback_wait_p50_ms', '不可用')} / {summary.get('detection_handoff', {}).get('publish_to_callback_wait_p95_ms', '不可用')} ms",
             f"- 已处理但未检测到目标：{summary.get('no_target_count', 0)}",
             f"- 有输入但无决策：{summary.get('no_decision_count', 0)}",
             f"- 验证状态：`{summary.get('validation', {}).get('valid', False)}`", "",
             "## FIFO 调度器", "",
             f"- 到达/入队/出队：{summary.get('scheduler_arrival_count', '不适用')} / {summary.get('scheduler_enqueue_count', '不适用')} / {summary.get('scheduler_dequeue_count', '不适用')}",
             f"- 队列等待 P50/P95：{fmt('scheduler_queue_wait_p50_ms', ' ms')} / {fmt('scheduler_queue_wait_p95_ms', ' ms')}；最大队列深度：{summary.get('scheduler_max_queue_depth', '不适用')}",
             f"- Worker 数：{summary.get('worker_count', '不适用')}；Busy/Idle：{fmt('worker_busy_time_sec', ' s')} / {fmt('worker_idle_time_sec', ' s')}",
             f"- Scheduler drop / overflow / processing error：{summary.get('scheduler_drop_count', '不适用')} / {summary.get('queue_overflow_count', '不适用')} / {summary.get('processing_error_count', '不适用')}",
             f"- 排空时长：{fmt('worker_drain_duration_ms', ' ms')}；关闭时剩余任务：{summary.get('worker_remaining_task_count', '不适用')}；正常关闭：{summary.get('worker_shutdown_complete', '不适用')}", "",
             "## 口径说明", "",
             "感知服务时间为感知回调入口至回调处理完成；YOLO API 时间由模型 API 单调起止时刻计算，`model_call_ms` 为检测器内部计时的交叉核对；决策执行时间为决策回调入口至决策结果就绪；端到端延迟和逐帧决策 AoI 截止于结果就绪，实际决策输出速率按决策消息发布调用时刻统计。上述跨进程间隔使用同一主机 `CLOCK_MONOTONIC` 纳秒时间戳。时间加权 AoI 在观察窗口内按决策端已获得的最新源注入时刻积分，迟到旧帧不回退最新源时刻。历史日志缺少单调字段时，不生成伪造的单调时延或 AoI。", "",
             "## 原始数据", "",
             "- [`inputs.csv`](./inputs.csv)、[`perception_received.csv`](./perception_received.csv)、[`perception.csv`](./perception.csv)、[`decisions.csv`](./decisions.csv)：分阶段原始记录。",
             "- [`scheduler_events.csv`](./scheduler_events.csv) 与 [`scheduler_state.json`](./scheduler_state.json)：FIFO 事件及 Worker/队列汇总（仅 fifo_worker 模式）。",
             "- [`frames.csv`](./frames.csv)：按 `frame_id` 左关联的逐帧结果。",
             "- [`detection_publish_events.csv`](./detection_publish_events.csv)、[`detection_received.csv`](./detection_received.csv)、[`handoff_frames.csv`](./handoff_frames.csv)：检测发布调用/返回、决策 callback 入口/退出和逐帧交接关联。",
             "- [`summary.json`](./summary.json) 与 [`validation.json`](./validation.json)：机器可读汇总及完整性校验。", ""]
    (output / "report.md").write_text("\n".join(lines), encoding="utf-8")


def summarize(output):
    """先校验，再计算；校验失败保存诊断并抛出异常，禁止生成可信结果。

    :param output: 包含各节点原始 CSV 的实验目录。
    :returns: 已写入 ``summary.json`` 的字典。
    """
    output = Path(output)
    handoff = None
    tables = []
    header_errors = []
    for name, fields in (("inputs", [*INPUT_TIMES, "video_time_sec"]),
                         ("perception", [*PERCEPTION_TIMES, "detection_count"]),
                         ("decisions", [*DECISION_TIMES, "status", "action", "target_visible"])):
        values, header = read_rows(output / f"{name}.csv")
        missing = set(["frame_id", *fields]) - set(header)
        if missing:
            header_errors.append(f"{name}: missing columns {sorted(missing)}")
        tables.append(values)
    errors, (imap, pmap, dmap) = validate_logs(*tables)
    try:
        received_map = _event_map(output / "perception_received.csv")
    except (ValueError, KeyError) as exc:
        received_map = {}
        errors.append(f"perception_received: {exc}")
    if not received_map:
        # Legacy data has no separate receive ledger; completed perception rows are the only evidence.
        received_map = {fid: row for fid, row in pmap.items()}
    scheduler_errors, scheduler_map = scheduler_events(output / "scheduler_events.csv")
    errors.extend(scheduler_errors)
    for fid, row in received_map.items():
        if fid not in imap:
            errors.append(f"perception_received: unknown input frame_id {fid}")
        for key in ("receive_time_unix_sec", "receive_monotonic_ns"):
            if row.get(key) not in (None, ""):
                value = float(row[key])
                if not math.isfinite(value) or value < 0:
                    errors.append(f"perception_received: invalid {key} for frame {fid}")
    errors = header_errors + errors
    window = (None, None, "invalid")
    if not errors:
        try:
            window = observation_window(output, imap, dmap)
        except (ValueError, TypeError, KeyError) as exc:
            errors.append(f"observation: {exc}")
    validation = {"valid": not errors, "errors": errors,
                  "raw_input_count": len(tables[0]), "raw_perception_count": len(tables[1]),
                  "raw_perception_received_count": len(received_map),
                  "raw_decision_message_count": len(tables[2])}
    write_json(output / "validation.json", validation)
    if errors:
        write_json(output / "summary.json", {"schema_version": 2, "status": "invalid_logs", **validation})
        raise ValueError("invalid experiment logs; see validation.json")
    handoff = detection_handoff(output, imap, dmap)
    if handoff is not None:
        with (output / "handoff_frames.csv").open("w", newline="", encoding="utf-8") as stream:
            fields = list(handoff["frame_rows"][0]) if handoff["frame_rows"] else [
                "frame_id", "perception_completed", "detection_publish_called",
                "detection_publish_returned", "decision_callback_entered", "message_parsed",
                "decision_completed", "publish_to_callback_wait_ms",
                "decision_aoi_at_callback_entry_ms", "callback_duration_ms", "parse_status",
                "decision_status", "exception_type", "exception_message"]
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(handoff["frame_rows"])
    frames = []
    for fid, source in imap.items():
        row = {**source, **pmap.get(fid, {}), **dmap.get(fid, {})}
        events = scheduler_map.get(fid, {})
        for event_name, column in (("scheduler_arrival", "scheduler_arrival_monotonic_ns"),
                                   ("enqueue", "enqueue_monotonic_ns"),
                                   ("dequeue", "dequeue_monotonic_ns"),
                                   ("inference_start", "scheduler_inference_start_monotonic_ns"),
                                   ("inference_end", "scheduler_inference_end_monotonic_ns"),
                                   ("perception_publish", "scheduler_publish_monotonic_ns")):
            row[column] = events.get(event_name, {}).get("time_monotonic_ns", "")
        enqueue_event = events.get("enqueue", {})
        dequeue_event = events.get("dequeue", {})
        row["queue_depth_at_enqueue"] = enqueue_event.get("queue_depth", "")
        row["queue_depth_at_dequeue"] = dequeue_event.get("queue_depth", "")
        row["scheduler_status"] = events.get("processing_error", {}).get(
            "event", "processing_error" if "processing_error" in events else
            events.get("queue_overflow", {}).get("event", "") or
            events.get("latest_replace_old", {}).get("event", "") or
            events.get("task_complete", {}).get("status", ""))
        if enqueue_event and dequeue_event:
            row["queue_wait_ms"] = (int(dequeue_event["time_monotonic_ns"]) -
                                    int(enqueue_event["time_monotonic_ns"])) / 1e6
        row["status"] = row.get("status") or "no_decision"
        if fid in dmap:
            row["frame_processing_status"] = "decision_completed"
        elif fid in pmap:
            row["frame_processing_status"] = "perception_completed_no_decision"
        elif fid in received_map:
            row["frame_processing_status"] = "perception_received_not_completed"
        else:
            row["frame_processing_status"] = "not_received_by_perception"
        row["perception_received"] = fid in received_map
        row["perception_completed"] = fid in pmap
        row["decision_completed"] = fid in dmap
        if fid in pmap:
            receive_record = received_map.get(fid, row)
            receive_wall = receive_record.get("receive_time_unix_sec", row[PERCEPTION_TIMES[0]])
            row["publish_to_receive_ms"] = 1000 * (
                float(receive_wall) - float(row[INPUT_TIMES[-1]]))
            # 旧日志没有单调时钟耗时，兼容回退；保留旧字段供历史分析。
            row["detector_call_ms"] = float(
                row.get("detector_call_ms") or
                1000 * (float(row[PERCEPTION_TIMES[2]]) - float(row[PERCEPTION_TIMES[1]])))
            row["inference_call_ms"] = row["detector_call_ms"]
            if row.get("callback_complete_monotonic_ns") and row.get("receive_monotonic_ns"):
                row["perception_service_ms"] = (
                    int(row["callback_complete_monotonic_ns"]) - int(row["receive_monotonic_ns"])) / 1e6
            if row.get("yolo_start_monotonic_ns") and row.get("yolo_end_monotonic_ns"):
                row["yolo_api_time_ms"] = (
                    int(row["yolo_end_monotonic_ns"]) - int(row["yolo_start_monotonic_ns"])) / 1e6
            if row.get("receive_monotonic_ns") and source.get("publish_monotonic_ns"):
                receive_mono_ns = receive_record.get("receive_monotonic_ns", row["receive_monotonic_ns"])
                if receive_mono_ns not in (None, ""):
                    row["publish_to_receive_ms"] = (
                        int(receive_mono_ns) - int(source["publish_monotonic_ns"])) / 1e6
        if fid in dmap:
            row["publish_to_decision_ms"] = 1000 * (
                float(row[DECISION_TIMES[-1]]) - float(row[INPUT_TIMES[-1]]))
            row["decision_age_ms"] = 1000 * (float(row[DECISION_TIMES[-1]]) - float(row[INPUT_TIMES[0]]))
            if row.get("decision_receive_monotonic_ns") and row.get("decision_output_monotonic_ns"):
                row["decision_execution_ms"] = (
                    int(row["decision_output_monotonic_ns"]) - int(row["decision_receive_monotonic_ns"])) / 1e6
            if row.get("decision_output_monotonic_ns") and source.get("inject_monotonic_ns"):
                row["end_to_end_latency_ms"] = (
                    int(row["decision_output_monotonic_ns"]) - int(source["inject_monotonic_ns"])) / 1e6
                row["decision_aoi_ms"] = row["end_to_end_latency_ms"]
                row["decision_age_ms"] = row["end_to_end_latency_ms"]
            if row.get("decision_output_monotonic_ns") and source.get("publish_monotonic_ns"):
                row["publish_to_decision_ms"] = (
                    int(row["decision_output_monotonic_ns"]) - int(source["publish_monotonic_ns"])) / 1e6
        frames.append(row)
    fields = ["frame_id", "video_time_sec", *INPUT_TIMES, *INPUT_MONO, *PERCEPTION_TIMES,
              *PERCEPTION_MONO, *DECISION_TIMES, *DECISION_MONO,
              "video_loop_index", "source_frame_index", "scheduled_monotonic_ns",
              "publish_call_monotonic_ns", "publish_jitter_ms", "scheduler_arrival_monotonic_ns",
              "enqueue_monotonic_ns", "dequeue_monotonic_ns", "scheduler_inference_start_monotonic_ns",
              "scheduler_inference_end_monotonic_ns", "scheduler_publish_monotonic_ns",
              "queue_depth_at_enqueue", "queue_depth_at_dequeue", "queue_wait_ms", "scheduler_status",
              "model_call_ms", "detector_call_ms", "inference_call_ms", "detection_count", "target_visible",
              "status", "action", "target_error", "selected_box", "publish_to_receive_ms",
              "publish_to_decision_ms", "decision_age_ms", "perception_service_ms",
              "yolo_api_time_ms", "decision_execution_ms", "end_to_end_latency_ms", "decision_aoi_ms",
              "frame_processing_status", "perception_received", "perception_completed", "decision_completed"]
    with (output / "frames.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(frames)
    mono_available = (bool(imap) and all(row.get("inject_monotonic_ns") for row in imap.values()) and
                      all(row.get("decision_output_monotonic_ns") and
                          imap[fid].get("inject_monotonic_ns") for fid, row in dmap.items()))
    if mono_available:
        updates = sorted((int(row["decision_output_monotonic_ns"]) / 1e9,
                          int(imap[fid]["inject_monotonic_ns"]) / 1e9) for fid, row in dmap.items())
        start_mono_ns = json.loads((output / "replay_state.json").read_text()).get(
            "observation_start_monotonic_ns") if (output / "replay_state.json").exists() else None
        end_mono_ns = json.loads((output / "replay_state.json").read_text()).get(
            "observation_end_monotonic_ns") if (output / "replay_state.json").exists() else None
        start_mono = start_mono_ns / 1e9 if start_mono_ns is not None else None
        end_mono = end_mono_ns / 1e9 if end_mono_ns is not None else None
    else:
        updates = sorted((float(row[DECISION_TIMES[-1]]), float(imap[fid][INPUT_TIMES[0]]))
                         for fid, row in dmap.items())
        start_mono = end_mono = None
    published = [int(r["publish_monotonic_ns"]) / 1e9 for r in imap.values()
                 if r.get("publish_monotonic_ns")] if mono_available else [float(r[INPUT_TIMES[-1]]) for r in imap.values()]
    start, end, window_source = window
    if mono_available and start_mono is not None and end_mono is not None:
        duration = end_mono - start_mono
        active_decision_times = {fid: int(row["decision_publish_call_monotonic_ns"]) / 1e9
                                 for fid, row in dmap.items()}
        window_start, window_end = start_mono, end_mono
    else:
        duration = end - start if start is not None and end is not None else 0
        active_decision_times = {fid: float(row[DECISION_TIMES[-1]]) for fid, row in dmap.items()}
        window_start, window_end = start, end
    active_ids = {fid for fid, timestamp in active_decision_times.items()
                  if window_start is not None and window_start <= timestamp <= window_end}
    active_outputs = sorted(active_decision_times[fid] for fid in active_ids)
    intervals = [1000 * (b - a) for a, b in zip(active_outputs, active_outputs[1:])]
    if mono_available and window_start is not None:
        active_input_ids = {fid for fid, row in imap.items()
                            if window_start <= int(row["inject_monotonic_ns"]) / 1e9 <= window_end}
    else:
        active_input_ids = {fid for fid, row in imap.items()
                            if start is not None and start <= float(row[INPUT_TIMES[0]]) <= end}
    active_e2e = [float(frames_by_id["end_to_end_latency_ms"]) for frames_by_id in
                  ({int(frame["frame_id"]): frame for frame in frames}).values()
                  if int(frames_by_id["frame_id"]) in active_ids and
                  frames_by_id.get("end_to_end_latency_ms") not in (None, "")]
    scheduler_state_path = output / "scheduler_state.json"
    scheduler_state = (json.loads(scheduler_state_path.read_text(encoding="utf-8"))
                       if scheduler_state_path.exists() else {})
    config_path = output / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
    scheduler_mode = config.get("perception_mode")
    queued_waits = []
    queue_depths = []
    for events in scheduler_map.values():
        enqueue_event, dequeue_event = events.get("enqueue"), events.get("dequeue")
        if enqueue_event:
            if enqueue_event.get("queue_depth") not in (None, ""):
                queue_depths.append(int(enqueue_event["queue_depth"]))
        if enqueue_event and dequeue_event:
            queued_waits.append((int(dequeue_event["time_monotonic_ns"]) -
                                  int(enqueue_event["time_monotonic_ns"])) / 1e6)
    scheduler_event_rows, _ = read_rows(output / "scheduler_events.csv") if (
        output / "scheduler_events.csv").exists() else ([], [])
    overflow_count = sum(row.get("event") == "queue_overflow" for row in scheduler_event_rows)
    rejected_count = sum(row.get("event") == "not_accepting" for row in scheduler_event_rows)
    superseded_count = sum(row.get("event") == "latest_replace_old" for row in scheduler_event_rows)
    processing_error_count = sum(row.get("event") == "processing_error" for row in scheduler_event_rows)
    scheduler_arrival_count = sum(row.get("event") == "scheduler_arrival" for row in scheduler_event_rows)
    scheduler_enqueue_count = sum(row.get("event") in ("enqueue", "latest_enqueue") for row in scheduler_event_rows)
    scheduler_dequeue_count = sum(row.get("event") in ("dequeue", "latest_dequeue") for row in scheduler_event_rows)
    completed_count = sum(row.get("event") in ("task_complete", "latest_task_complete") and
                          row.get("status") == "completed" for row in scheduler_event_rows)
    event_max_depth = max((int(row["max_queue_depth"]) for row in scheduler_event_rows
                           if row.get("max_queue_depth") not in (None, "")), default=0)
    visible = [r for r in dmap.values() if r["status"] != "no_target"]
    summary = {"schema_version": 2, "status": "valid_logs", "window_source": window_source,
               "measurement_clock": "CLOCK_MONOTONIC on one host" if mono_available else "legacy Unix wall clock",
               "aoi_source_time": "input injection time",
               "input_count": len(imap), "decision_count": len(dmap),
               "perception_received_count": len(received_map),
               "perception_completed_count": len(pmap),
               "input_minus_perception_received_count": len(imap) - len(set(imap) & set(received_map)),
               "perception_received_minus_completed_count": len(set(received_map) - set(pmap)),
               "perception_completed_minus_decision_count": len(set(pmap) - set(dmap)),
               "decision_message_count": len(tables[2]), "decision_count_in_window": len(active_ids),
               "late_decision_count": len(dmap) - len(active_ids),
               "active_input_count": len(active_input_ids),
               "active_input_without_in_window_decision_count": len(active_input_ids - active_ids),
               "active_input_without_in_window_decision_ratio": (
                   len(active_input_ids - active_ids) / len(active_input_ids) if active_input_ids else None),
               "drain_decision_count": len(dmap) - len(active_ids),
               "input_fps": (len(published) - 1) / (published[-1] - published[0])
               if len(published) > 1 and published[-1] > published[0] else None,
               "perception_received_fps": len(received_map) / duration if duration > 0 else None,
               "perception_completed_fps": len(pmap) / duration if duration > 0 else None,
               "decision_fps": len(active_ids) / duration if duration > 0 else None,
               "effective_decision_fps": len(active_ids) / duration if duration > 0 else None,
               "no_decision_count": len(set(imap) - set(dmap)),
               "no_decision_ratio": len(set(imap) - set(dmap)) / len(imap) if imap else None,
               "target_visible_count": len(visible),
               "target_center_count": sum(r["status"] == "target_center" for r in dmap.values()),
               "no_target_count": sum(r["status"] == "no_target" for r in dmap.values()),
               "target_center_among_visible_ratio": (
                   sum(r["status"] == "target_center" for r in visible) / len(visible)
                   if visible else None),
               "observation_duration_sec": duration,
               "decision_end_to_end_latency_in_window_p50_ms": percentile(active_e2e, .5),
               "decision_end_to_end_latency_in_window_p95_ms": percentile(active_e2e, .95),
               "input_frame_ids_contiguous": (not imap or sorted(imap) ==
                                               list(range(min(imap), max(imap) + 1))),
               "input_frame_id_gap_count": (max(imap) - min(imap) + 1 - len(imap) if imap else 0),
               "video_loop_count": json.loads((output / "replay_state.json").read_text(
                   encoding="utf-8")).get("video_loop_count") if (output / "replay_state.json").exists()
                   else None,
               "publish_jitter_p50_ms": percentile([float(r["publish_jitter_ms"]) for r in imap.values()
                                                      if r.get("publish_jitter_ms") not in (None, "")], .5),
               "publish_jitter_p95_ms": percentile([float(r["publish_jitter_ms"]) for r in imap.values()
                                                      if r.get("publish_jitter_ms") not in (None, "")], .95),
               "publish_jitter_peak_ms": max([float(r["publish_jitter_ms"]) for r in imap.values()
                                               if r.get("publish_jitter_ms") not in (None, "")], default=None),
               "scheduler_mode": scheduler_mode,
               "scheduler_arrival_count": (scheduler_arrival_count if scheduler_mode in ("fifo_worker", "latest_only") else
                                            0 if scheduler_mode == "legacy_sync" else None),
               "scheduler_enqueue_count": (scheduler_enqueue_count if scheduler_mode in ("fifo_worker", "latest_only") else
                                           0 if scheduler_mode == "legacy_sync" else None),
               "scheduler_dequeue_count": (scheduler_dequeue_count if scheduler_mode in ("fifo_worker", "latest_only") else
                                           0 if scheduler_mode == "legacy_sync" else None),
               "input_to_scheduler_arrival_missing_count": (len(imap) - scheduler_arrival_count
                                                             if scheduler_mode in ("fifo_worker", "latest_only") else
                                                             0 if scheduler_mode == "legacy_sync" else None),
               "scheduler_arrival_to_enqueue_missing_count": (scheduler_arrival_count - scheduler_enqueue_count
                                                               if scheduler_mode in ("fifo_worker", "latest_only") else
                                                               0 if scheduler_mode == "legacy_sync" else None),
               "scheduler_enqueue_to_perception_complete_missing_count": (
                   scheduler_enqueue_count - len(pmap) if scheduler_mode in ("fifo_worker", "latest_only") else
                   0 if scheduler_mode == "legacy_sync" else None),
               "scheduler_drop_count": (overflow_count + rejected_count if scheduler_mode in ("fifo_worker", "latest_only") else
                                        0 if scheduler_mode == "legacy_sync" else None),
               "queue_overflow_count": (overflow_count if scheduler_mode in ("fifo_worker", "latest_only") else
                                         0 if scheduler_mode == "legacy_sync" else None),
               "scheduler_superseded_count": superseded_count if scheduler_mode == "latest_only" else 0,
               "scheduler_completed_count": completed_count if scheduler_mode in ("fifo_worker", "latest_only") else None,
               "scheduler_conservation_unaccounted_count": (
                   scheduler_arrival_count - completed_count - superseded_count - processing_error_count
                   if scheduler_mode == "latest_only" else None),
               "scheduler_policy": scheduler_state.get("policy"),
               "processing_error_count": (processing_error_count if scheduler_mode in ("fifo_worker", "latest_only") else
                                          0 if scheduler_mode == "legacy_sync" else None),
               "scheduler_queue_wait_p50_ms": percentile(queued_waits, .5),
               "scheduler_queue_wait_p95_ms": percentile(queued_waits, .95),
               "scheduler_max_queue_depth": (scheduler_state.get("max_queue_depth", event_max_depth)
                                              if scheduler_mode in ("fifo_worker", "latest_only") else None),
               "scheduler_current_queue_depth": scheduler_state.get("current_queue_depth")
               if scheduler_mode in ("fifo_worker", "latest_only") else None,
               "scheduler_capacity": (1 if scheduler_mode == "latest_only" else config.get("scheduler_capacity") if scheduler_mode == "fifo_worker"
                                      else None),
               "worker_count": scheduler_state.get("worker_count") if scheduler_mode in ("fifo_worker", "latest_only")
               else 0 if scheduler_mode == "legacy_sync" else None,
               "worker_busy_time_sec": scheduler_state.get("worker_busy_time_sec"),
               "worker_idle_time_sec": scheduler_state.get("worker_idle_time_sec"),
               "worker_drain_duration_ms": scheduler_state.get("drain_duration_ms"),
               "worker_shutdown_complete": scheduler_state.get("shutdown_complete"),
               "worker_remaining_task_count": scheduler_state.get("remaining_task_count"),
               "scheduler_superseded_frame_ids": [row.get("replaced_frame_id") for row in scheduler_event_rows
                                                   if row.get("event") == "latest_replace_old"],
               "scheduler_unfinished_frame_ids": sorted(set(imap) - set(dmap)) if scheduler_mode == "latest_only" else []}
    for field in ("publish_to_decision_ms", "decision_age_ms", "model_call_ms", "detector_call_ms",
                  "perception_service_ms", "yolo_api_time_ms", "decision_execution_ms",
                  "end_to_end_latency_ms"):
        values = [float(r[field]) for r in frames if r.get(field) not in (None, "")]
        for label, fraction in (("p50", .5), ("p95", .95)):
            summary[f"{field[:-3]}_{label}_ms"] = percentile(values, fraction)
    summary.update({"decision_interval_p50_ms": percentile(intervals, .5),
                    "decision_interval_p95_ms": percentile(intervals, .95)})
    if handoff is not None:
        summary["detection_handoff"] = {key: value for key, value in handoff.items()
                                        if key != "frame_rows"}
    if mono_available and start_mono is not None and end_mono is not None:
        summary.update(aoi_metrics(updates, start_mono, end_mono))
        summary["aoi_clock"] = "CLOCK_MONOTONIC"
    elif start is not None:
        summary.update(aoi_metrics(updates, start, end))
        summary["aoi_clock"] = "legacy Unix wall clock"
        summary["aoi_observation_start_unix_sec"] = start
        summary["aoi_observation_end_unix_sec"] = end
    else:
        summary.update({"aoi_time_mean_ms": None, "aoi_peak_ms": None, "aoi_coverage_sec": 0,
                        "aoi_time_p95_ms": None, "aoi_coverage_ratio": None,
                        "aoi_undefined_sec": 0, "first_decision_wait_ms": None})
        summary["aoi_clock"] = "unavailable"
    status_path = output / "run_status.json"
    run_status = json.loads(status_path.read_text()) if status_path.exists() else {}
    summary["run_state"] = run_status.get("state", "legacy_unverified")
    summary["comparison_eligible"] = summary["run_state"] == "completed" and window_source == "replay_window"
    summary["resources"] = resource_summary(output / "resources.csv", start, end)
    summary["validation"] = validation
    write_json(output / "summary.json", summary)
    write_markdown_report(output, summary)
    return summary
