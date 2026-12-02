"""ROS1 回放、感知和决策适配；算法与统计分别位于独立模块。"""

import json
import threading
import time
from pathlib import Path

from uav01_baseline.messages import select_target, state_from_target
from uav01_collaboration.fifo_scheduler import FifoWorker, LatestOnlyWorker
from uav01_baseline.policy import RulePolicy
from uav01_baseline.detector import YOLODetector
from .transport import (decode_perception, encode_perception,
                        parse_source_header_metadata, source_header)

_rows = _stamp = _write_json = None


def configure_runtime_io(rows, stamp, write_json):
    """Inject the experiment-owned output adapters without coupling this ROS package to 05."""
    global _rows, _stamp, _write_json
    _rows, _stamp, _write_json = rows, stamp, write_json


def _require_runtime_io():
    if _rows is None or _stamp is None or _write_json is None:
        raise RuntimeError("ROS runtime IO adapters were not configured by the experiment runner")


def rows(*args, **kwargs):
    _require_runtime_io()
    return _rows(*args, **kwargs)


def stamp():
    _require_runtime_io()
    return _stamp()


def write_json(*args, **kwargs):
    _require_runtime_io()
    return _write_json(*args, **kwargs)

TOPIC_IMAGE = "/experiment/image"
TOPIC_DETECTION = "/experiment/detection"
TOPIC_DECISION = "/experiment/decision"


def wait_for_subscriber(pub, timeout):
    """有界等待下游连接，所有节点使用统一的启动超时配置。"""
    import rospy
    deadline = time.monotonic() + timeout
    while not rospy.is_shutdown() and pub.get_num_connections() == 0:
        if time.monotonic() >= deadline:
            raise TimeoutError("downstream subscriber did not connect")
        time.sleep(.05)
    if rospy.is_shutdown():
        raise RuntimeError("shutdown while waiting for subscriber")


def serve(args, role, topic, message_type, callback, stream, extra_streams=(),
          queue_size=None, **options):
    """让回调故障成为节点失败，并等待正在写日志的回调结束后关闭文件。"""
    import rospy
    lock = threading.Lock()
    failures = []

    def guarded(message):
        error = None
        with lock:
            if failures:
                return
            try:
                callback(message)
            except Exception as exc:
                error = f"{type(exc).__name__}: {exc}"
                failures.append(error)
        if error:
            try:
                write_json(Path(args.output) / f"{role}_error.json",
                           {"error": error, "time": stamp()})
            finally:
                rospy.signal_shutdown(error)

    subscriber = None
    try:
        subscriber = rospy.Subscriber(topic, message_type, guarded,
                                      queue_size=queue_size or args.queue, **options)
        write_json(Path(args.output) / f"{role}_ready.json", {"ready_time_unix_sec": stamp()})
        rospy.spin()
    finally:
        if subscriber is not None:
            subscriber.unregister()
        with lock:
            stream.close()
            for extra_stream in extra_streams:
                extra_stream.close()
    if failures:
        raise RuntimeError(failures[0])


def replay(args):
    """回放固定视频；观察窗口从首帧注入持续至末帧发布后一个设定周期。

    :param args: 经校验的回放配置。
    """
    import cv2
    import rospy
    from cv_bridge import CvBridge
    from sensor_msgs.msg import Image

    rospy.init_node("experiment_replay")
    pub = rospy.Publisher(TOPIC_IMAGE, Image, queue_size=args.image_pub_queue)
    bridge = CvBridge()
    cap = cv2.VideoCapture(args.video)
    stream = None
    try:
        if not cap.isOpened():
            raise ValueError(f"video cannot be opened: {args.video}")
        stream, writer = rows(Path(args.output) / "inputs.csv",
                              ["frame_id", "video_time_sec", "inject_time_unix_sec", "publish_time_unix_sec",
                               "inject_monotonic_ns", "publish_monotonic_ns", "scheduled_monotonic_ns",
                               "publish_call_monotonic_ns", "publish_jitter_ms", "video_loop_index",
                               "source_frame_index"])
        wait_for_subscriber(pub, args.startup_timeout)
        period = 1 / args.fps
        next_at = time.monotonic()
        frame_id = 0
        loop_index = 0
        source_frame_index = 0
        first_injection = last_publish = None
        first_injection_mono = last_publish_mono = None
        duration_deadline = None
        state_path = Path(args.output) / "replay_state.json"
        while not rospy.is_shutdown():
            if duration_deadline is not None and time.monotonic() >= duration_deadline:
                break
            ok, image = cap.read()
            if not ok:
                if not args.loop_video:
                    break
                loop_index += 1
                if not cap.set(cv2.CAP_PROP_POS_FRAMES, 0):
                    raise RuntimeError("could not rewind video for loop playback")
                source_frame_index = 0
                ok, image = cap.read()
                if not ok:
                    raise RuntimeError("could not read first frame after video rewind")
            time.sleep(max(0, next_at - time.monotonic()))
            scheduled_mono = next_at
            if duration_deadline is not None and time.monotonic() >= duration_deadline:
                break
            video_time = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
            injected = stamp()
            injected_mono = time.monotonic_ns()
            msg = bridge.cv2_to_imgmsg(image, encoding="bgr8")
            # Conversion may cross the fixed replay deadline after the loop's
            # pre-read check. Do not publish an out-of-window boundary frame.
            if duration_deadline is not None and time.monotonic() >= duration_deadline:
                break
            msg.header.stamp = rospy.Time.from_sec(injected)
            msg.header.frame_id = source_header(frame_id, injected_mono)
            published = stamp()
            published_mono = time.monotonic_ns()
            pub.publish(msg)
            publish_mono = time.monotonic()
            writer.writerow({"frame_id": frame_id, "video_time_sec": video_time,
                             "inject_time_unix_sec": injected, "publish_time_unix_sec": published,
                             "inject_monotonic_ns": injected_mono,
                             "publish_monotonic_ns": published_mono,
                             "scheduled_monotonic_ns": int(scheduled_mono * 1e9),
                             "publish_call_monotonic_ns": published_mono,
                             "publish_jitter_ms": (published_mono / 1e9 - scheduled_mono) * 1000,
                             "video_loop_index": loop_index,
                             "source_frame_index": source_frame_index})
            if first_injection is None:
                first_injection = injected
                first_injection_mono = injected_mono
                duration_deadline = (injected_mono / 1e9 + args.duration
                                     if args.duration is not None else None)
                write_json(state_path, {"status": "running", "observation_start_unix_sec": injected,
                                        "observation_start_monotonic_ns": injected_mono})
            last_publish = published
            last_publish_mono = published_mono
            frame_id += 1
            source_frame_index += 1
            next_at = max(next_at + period, time.monotonic())
        if rospy.is_shutdown():
            raise RuntimeError("replay interrupted")
        if frame_id and duration_deadline is None:
            time.sleep(max(0, publish_mono + period - time.monotonic()))
        # 时长模式使用固定活动窗口；排空阶段的结果不延长 AoI 积分区间。
        observation_end_mono = (int(duration_deadline * 1e9) if duration_deadline is not None else
                                last_publish_mono + int(period * 1e9) if frame_id else None)
        observation_end_unix = ((first_injection + args.duration) if duration_deadline is not None else
                                last_publish + period if frame_id else None)
        write_json(state_path, {"status": "complete", "input_count": frame_id,
                               "last_published_frame_id": frame_id - 1 if frame_id else None,
                               "observation_start_unix_sec": first_injection,
                               "observation_end_unix_sec": observation_end_unix,
                               "observation_start_monotonic_ns": first_injection_mono if frame_id else None,
                               "observation_end_monotonic_ns": observation_end_mono,
                               "duration_sec": args.duration,
                               "loop_video": bool(args.loop_video),
                               "video_loop_count": loop_index + 1 if frame_id else 0})
        time.sleep(.5)  # 允许异步发布队列发送末帧；这段时间归入排空阶段。
        if frame_id:
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["publisher_finished_monotonic_ns"] = time.monotonic_ns()
            state["publisher_finished_unix_sec"] = stamp()
            write_json(state_path, state)
    finally:
        cap.release()
        if stream is not None:
            stream.close()


def _perception_legacy_sync(args):
    """固定配置推理，分别记录模型 API 和完整检测器的耗时。"""
    import cv2
    import rospy
    from cv_bridge import CvBridge
    from sensor_msgs.msg import Image
    from std_msgs.msg import String

    rospy.init_node("experiment_perception")
    bridge = CvBridge()
    detector = YOLODetector(args.model, args.image_size, args.confidence, args.device)
    if args.video:
        cap = cv2.VideoCapture(args.video)
        try:
            ok, image = cap.read()
            if not ok:
                raise ValueError("cannot read warmup frame")
            detector.predict(image)
        finally:
            cap.release()
    pub = rospy.Publisher(TOPIC_DETECTION, String, queue_size=args.detection_pub_queue)
    wait_for_subscriber(pub, args.startup_timeout)
    stream, writer = rows(Path(args.output) / "perception.csv",
                          ["frame_id", "receive_time_unix_sec", "image_conversion_complete_unix_sec",
                           "inference_start_unix_sec", "inference_end_unix_sec",
                           "perception_publish_time_unix_sec",
                           "perception_publish_call_unix_sec", "perception_publish_complete_unix_sec",
                           "callback_complete_unix_sec", "receive_monotonic_ns",
                           "image_conversion_complete_monotonic_ns", "inference_start_monotonic_ns",
                           "inference_end_monotonic_ns", "yolo_start_monotonic_ns", "yolo_end_monotonic_ns",
                           "perception_publish_call_monotonic_ns",
                           "perception_publish_complete_monotonic_ns", "callback_complete_monotonic_ns",
                           "model_call_ms", "detector_call_ms", "detection_count"])
    receive_stream, receive_writer = rows(Path(args.output) / "perception_received.csv",
                                          ["frame_id", "receive_time_unix_sec", "receive_monotonic_ns"])
    publish_event_stream, publish_event_writer = rows(
        Path(args.output) / "detection_publish_events.csv",
        ["frame_id", "event", "time_monotonic_ns"], buffering=8192)

    def callback(message):
        received = stamp()
        received_mono = time.monotonic_ns()
        fid, injected_mono = parse_source_header_metadata(message.header.frame_id)
        receive_writer.writerow({"frame_id": fid, "receive_time_unix_sec": received,
                                 "receive_monotonic_ns": received_mono})
        image = bridge.imgmsg_to_cv2(message, desired_encoding="bgr8")
        conversion_done = stamp()
        conversion_done_mono = time.monotonic_ns()
        started = stamp()
        started_mono = time.monotonic_ns()
        mono = time.perf_counter()
        result = detector.predict(image, fid, message.header.stamp.to_sec())
        detector_ms = (time.perf_counter() - mono) * 1000
        ended = stamp()
        ended_mono = time.monotonic_ns()
        result.capture_monotonic_ns = injected_mono
        payload = String(data=encode_perception(result, injected_mono))
        published = stamp()
        published_mono = time.monotonic_ns()
        publish_event_writer.writerow({"frame_id": fid, "event": "publish_call",
                                       "time_monotonic_ns": published_mono})
        pub.publish(payload)
        publish_complete = stamp()
        publish_complete_mono = time.monotonic_ns()
        publish_event_writer.writerow({"frame_id": fid, "event": "publish_return",
                                       "time_monotonic_ns": publish_complete_mono})
        completed = stamp()
        completed_mono = time.monotonic_ns()
        writer.writerow({"frame_id": fid, "receive_time_unix_sec": received,
                         "image_conversion_complete_unix_sec": conversion_done,
                         "inference_start_unix_sec": started, "inference_end_unix_sec": ended,
                         "perception_publish_time_unix_sec": published,
                         "perception_publish_call_unix_sec": published,
                         "perception_publish_complete_unix_sec": publish_complete,
                         "callback_complete_unix_sec": completed,
                         "receive_monotonic_ns": received_mono,
                         "image_conversion_complete_monotonic_ns": conversion_done_mono,
                         "inference_start_monotonic_ns": started_mono,
                         "inference_end_monotonic_ns": ended_mono,
                         "yolo_start_monotonic_ns": detector.last_model_start_monotonic_ns,
                         "yolo_end_monotonic_ns": detector.last_model_end_monotonic_ns,
                         "perception_publish_call_monotonic_ns": published_mono,
                         "perception_publish_complete_monotonic_ns": publish_complete_mono,
                         "callback_complete_monotonic_ns": completed_mono,
                         "model_call_ms": result.inference_time_ms, "detector_call_ms": detector_ms,
                         "detection_count": len(result.detections)})

    serve(args, "perception", TOPIC_IMAGE, Image, callback, stream,
          extra_streams=(receive_stream, publish_event_stream),
          queue_size=args.image_sub_queue, buff_size=2**26)


def perception(args):
    """按配置选择原同步回调或单 Worker FIFO 感知节点。"""
    if args.perception_mode in ("fifo_worker", "latest_only"):
        return _perception_fifo_worker(args)
    return _perception_legacy_sync(args)


def _perception_fifo_worker(args):
    """将 ROS 回调与唯一 YOLO Worker 解耦，FIFO 满时明确失败。"""
    import cv2
    import rospy
    from cv_bridge import CvBridge
    from sensor_msgs.msg import Image
    from std_msgs.msg import String

    rospy.init_node("experiment_perception")
    bridge = CvBridge()
    detector = YOLODetector(args.model, args.image_size, args.confidence, args.device)
    if args.video:
        cap = cv2.VideoCapture(args.video)
        try:
            ok, image = cap.read()
            if not ok:
                raise ValueError("cannot read warmup frame")
            detector.predict(image)
        finally:
            cap.release()
    pub = rospy.Publisher(TOPIC_DETECTION, String, queue_size=args.detection_pub_queue)
    wait_for_subscriber(pub, args.startup_timeout)
    output = Path(args.output)
    stream, writer = rows(output / "perception.csv",
        ["frame_id", "receive_time_unix_sec", "image_conversion_complete_unix_sec",
         "inference_start_unix_sec", "inference_end_unix_sec", "perception_publish_time_unix_sec",
         "perception_publish_call_unix_sec", "perception_publish_complete_unix_sec",
         "callback_complete_unix_sec", "receive_monotonic_ns",
         "image_conversion_complete_monotonic_ns", "inference_start_monotonic_ns",
         "inference_end_monotonic_ns", "yolo_start_monotonic_ns", "yolo_end_monotonic_ns",
         "perception_publish_call_monotonic_ns", "perception_publish_complete_monotonic_ns",
         "callback_complete_monotonic_ns", "model_call_ms", "detector_call_ms", "detection_count",
         "perception_mode", "scheduler_arrival_time_unix_sec", "scheduler_arrival_monotonic_ns",
         "enqueue_time_unix_sec", "enqueue_monotonic_ns", "dequeue_time_unix_sec",
         "dequeue_monotonic_ns", "queue_wait_ms", "queue_depth_at_enqueue",
         "queue_depth_at_dequeue", "max_queue_depth", "worker_id", "worker_busy_time_ms",
         "processing_status"])
    receive_stream, receive_writer = rows(output / "perception_received.csv",
        ["frame_id", "receive_time_unix_sec", "receive_monotonic_ns"])
    event_stream, event_writer = rows(output / "scheduler_events.csv",
        ["frame_id", "event", "time_unix_sec", "time_monotonic_ns", "queue_depth",
         "max_queue_depth", "queue_capacity", "worker_id", "status", "error",
         "incoming_frame_id", "replaced_frame_id", "enqueue_time", "replace_time",
         "dequeue_time", "replacement_reason"])
    publish_event_stream, publish_event_writer = rows(
        output / "detection_publish_events.csv",
        ["frame_id", "event", "time_monotonic_ns"], buffering=8192)
    log_lock = threading.Lock()
    receive_lock = threading.Lock()
    fifo = None

    def scheduler_event(event, task, queue_depth=None, max_queue_depth=None,
                        time_monotonic_ns=None, status="", error="", **details):
        mono_ns = time.monotonic_ns() if time_monotonic_ns is None else time_monotonic_ns
        row = {"frame_id": task.get("frame_id", ""), "event": event,
               "time_unix_sec": stamp(), "time_monotonic_ns": mono_ns,
               "queue_depth": "" if queue_depth is None else queue_depth,
               "max_queue_depth": "" if max_queue_depth is None else max_queue_depth,
               "queue_capacity": (1 if args.perception_mode == "latest_only"
                                  else args.scheduler_capacity), "worker_id": 0,
               "status": status, "error": error,
               "incoming_frame_id": details.get("incoming_frame_id", ""),
               "replaced_frame_id": details.get("replaced_frame_id", ""),
               "enqueue_time": details.get("enqueue_time", ""),
               "replace_time": details.get("replace_time", ""),
               "dequeue_time": details.get("dequeue_time", ""),
               "replacement_reason": details.get("replacement_reason", "")}
        with log_lock:
            event_writer.writerow(row)
        if event == "processing_error":
            write_json(output / "perception_error.json",
                       {"frame_id": task.get("frame_id"), "status": event, "error": error,
                        "time_unix_sec": row["time_unix_sec"], "time_monotonic_ns": mono_ns})

    def process(task, dequeue_ns, queue_depth):
        message = task["message"]
        fid = task["frame_id"]
        arrival_time = task["scheduler_arrival_time_unix_sec"]
        arrival_mono = task["scheduler_arrival_monotonic_ns"]
        image = bridge.imgmsg_to_cv2(message, desired_encoding="bgr8")
        conversion_done = stamp()
        conversion_done_mono = time.monotonic_ns()
        received = task["dequeue_time_unix_sec"]
        received_mono = dequeue_ns
        started = stamp()
        started_mono = time.monotonic_ns()
        scheduler_event("inference_start", task, queue_depth=queue_depth,
                        max_queue_depth=fifo.max_queue_depth, time_monotonic_ns=started_mono)
        detector_start = time.perf_counter()
        result = detector.predict(image, fid, message.header.stamp.to_sec())
        detector_ms = (time.perf_counter() - detector_start) * 1000
        ended = stamp()
        ended_mono = time.monotonic_ns()
        scheduler_event("inference_end", task, queue_depth=queue_depth,
                        max_queue_depth=fifo.max_queue_depth, time_monotonic_ns=ended_mono)
        result.capture_monotonic_ns = task["capture_monotonic_ns"]
        payload = String(data=encode_perception(result, result.capture_monotonic_ns))
        published = stamp()
        published_mono = time.monotonic_ns()
        publish_event_writer.writerow({"frame_id": fid, "event": "publish_call",
                                       "time_monotonic_ns": published_mono})
        pub.publish(payload)
        scheduler_event("perception_publish", task, queue_depth=queue_depth,
                        max_queue_depth=fifo.max_queue_depth, time_monotonic_ns=published_mono)
        publish_complete = stamp()
        publish_complete_mono = time.monotonic_ns()
        publish_event_writer.writerow({"frame_id": fid, "event": "publish_return",
                                       "time_monotonic_ns": publish_complete_mono})
        completed = stamp()
        completed_mono = time.monotonic_ns()
        writer.writerow({"frame_id": fid, "receive_time_unix_sec": received,
                         "image_conversion_complete_unix_sec": conversion_done,
                         "inference_start_unix_sec": started, "inference_end_unix_sec": ended,
                         "perception_publish_time_unix_sec": published,
                         "perception_publish_call_unix_sec": published,
                         "perception_publish_complete_unix_sec": publish_complete,
                         "callback_complete_unix_sec": completed,
                         "receive_monotonic_ns": received_mono,
                         "image_conversion_complete_monotonic_ns": conversion_done_mono,
                         "inference_start_monotonic_ns": started_mono,
                         "inference_end_monotonic_ns": ended_mono,
                         "yolo_start_monotonic_ns": detector.last_model_start_monotonic_ns,
                         "yolo_end_monotonic_ns": detector.last_model_end_monotonic_ns,
                         "perception_publish_call_monotonic_ns": published_mono,
                         "perception_publish_complete_monotonic_ns": publish_complete_mono,
                         "callback_complete_monotonic_ns": completed_mono,
                         "model_call_ms": result.inference_time_ms, "detector_call_ms": detector_ms,
                         "detection_count": len(result.detections), "perception_mode": args.perception_mode,
                         "scheduler_arrival_time_unix_sec": arrival_time,
                         "scheduler_arrival_monotonic_ns": arrival_mono,
                         "enqueue_time_unix_sec": task["enqueue_time_unix_sec"],
                         "enqueue_monotonic_ns": task["enqueue_monotonic_ns"],
                         "dequeue_time_unix_sec": task["dequeue_time_unix_sec"],
                         "dequeue_monotonic_ns": dequeue_ns,
                         "queue_wait_ms": (dequeue_ns - task["enqueue_monotonic_ns"]) / 1e6,
                         "queue_depth_at_enqueue": task["queue_depth_at_enqueue"],
                         "queue_depth_at_dequeue": queue_depth,
                         "max_queue_depth": fifo.max_queue_depth, "worker_id": 0,
                         "worker_busy_time_ms": (completed_mono - dequeue_ns) / 1e6,
                         "processing_status": "completed"})

    fifo = (LatestOnlyWorker(process, scheduler_event)
            if args.perception_mode == "latest_only"
            else FifoWorker(args.scheduler_capacity, process, scheduler_event))
    fifo.start()

    def callback(message):
        receive_time = stamp()
        receive_mono = time.monotonic_ns()
        try:
            fid, injected_mono = parse_source_header_metadata(message.header.frame_id)
            task = {"frame_id": fid, "message": message,
                    "scheduler_arrival_time_unix_sec": receive_time,
                    "scheduler_arrival_monotonic_ns": receive_mono,
                    "capture_monotonic_ns": injected_mono}
            with receive_lock:
                receive_writer.writerow({"frame_id": fid, "receive_time_unix_sec": receive_time,
                                         "receive_monotonic_ns": receive_mono})
            scheduler_event("scheduler_arrival", task, queue_depth=fifo.current_queue_depth,
                            max_queue_depth=fifo.max_queue_depth)
            result = fifo.enqueue(task)
            if not result["accepted"]:
                scheduler_event(result["status"], task, queue_depth=result["queue_depth"],
                                max_queue_depth=result["max_queue_depth"], status="failed",
                                error="queue_full_reject_new" if result["status"] == "queue_overflow" else
                                      "scheduler stopped accepting tasks")
                if not getattr(args, "continue_on_scheduler_overflow", False):
                    write_json(output / "perception_error.json",
                               {"frame_id": fid, "status": result["status"],
                                "queue_depth": result["queue_depth"],
                                "queue_capacity": args.scheduler_capacity,
                                "time_unix_sec": stamp(), "time_monotonic_ns": time.monotonic_ns()})
                    rospy.signal_shutdown(f"FIFO scheduler rejected frame {fid}: {result['status']}")
        except Exception as exc:
            write_json(output / "perception_error.json",
                       {"frame_id": locals().get("fid"), "status": "callback_error",
                        "error": f"{type(exc).__name__}: {exc}",
                        "time_unix_sec": stamp(), "time_monotonic_ns": time.monotonic_ns()})
            rospy.signal_shutdown(f"perception callback failed: {exc}")

    subscriber = None
    try:
        subscriber = rospy.Subscriber(TOPIC_IMAGE, Image, callback,
                                      queue_size=args.image_sub_queue, buff_size=2**26)
        rospy.on_shutdown(fifo.stop_accepting)
        write_json(output / "perception_ready.json",
                   {"ready_time_unix_sec": stamp(), "perception_mode": args.perception_mode,
                    "worker_count": fifo.worker_count,
                    "scheduler_capacity": (1 if args.perception_mode == "latest_only"
                                           else args.scheduler_capacity)})
        rospy.spin()
    finally:
        fifo.stop_accepting()
        if subscriber is not None:
            subscriber.unregister()
        shutdown_start_ns = time.monotonic_ns()
        stopped = fifo.drain_and_stop(args.worker_shutdown_timeout)
        state = fifo.snapshot()
        replay_path = output / "replay_state.json"
        publisher_finished_ns = None
        if replay_path.exists():
            publisher_finished_ns = json.loads(replay_path.read_text(encoding="utf-8")).get(
                "publisher_finished_monotonic_ns")
        worker_stop_ns = state.get("worker_stop_monotonic_ns")
        queue_drained_ns = state.get("queue_drained_monotonic_ns")
        state.update({"drain_shutdown_wait_ms": (time.monotonic_ns() - shutdown_start_ns) / 1e6,
                      "drain_duration_ms": (max(0, queue_drained_ns - publisher_finished_ns) / 1e6
                                            if queue_drained_ns is not None and publisher_finished_ns is not None
                                            else None),
                      "remaining_task_count": state.get("current_queue_depth"),
                      "shutdown_complete": stopped})
        write_json(output / "scheduler_state.json", state)
        stream.close(); receive_stream.close(); event_stream.close(); publish_event_stream.close()
        if not stopped:
            write_json(output / "perception_error.json",
                       {"status": "worker_shutdown_timeout", "state": state})
            raise TimeoutError("FIFO worker failed to drain before shutdown timeout")


def decision(args):
    """验证检测消息，一次选框，同时生成规则输出与日志。"""
    import rospy
    from std_msgs.msg import String

    rospy.init_node("experiment_decision")
    policy = RulePolicy(args.threshold)
    pub = rospy.Publisher(TOPIC_DECISION, String, queue_size=args.decision_pub_queue)
    stream, writer = rows(Path(args.output) / "decisions.csv",
                          ["frame_id", "decision_receive_time_unix_sec", "decision_output_time_unix_sec",
                           "decision_publish_call_unix_sec", "decision_publish_complete_unix_sec",
                           "decision_callback_complete_unix_sec", "decision_receive_monotonic_ns",
                           "decision_output_monotonic_ns", "decision_publish_call_monotonic_ns",
                           "decision_publish_complete_monotonic_ns", "decision_callback_complete_monotonic_ns",
                           "target_visible", "status", "action", "target_error", "selected_box"])
    received_stream, received_writer = rows(
        Path(args.output) / "detection_received.csv",
        ["event", "frame_id", "callback_entry_monotonic_ns", "callback_exit_monotonic_ns",
         "message_length", "parse_status", "decision_status", "exception_type",
         "exception_message", "decision_aoi_ms", "callback_duration_ms"],
        buffering=8192)

    def callback(message):
        entry_mono = time.monotonic_ns()
        frame_id = ""
        message_length = ""
        parse_status = "not_started"
        decision_status = "not_started"
        publish_call_mono = ""
        capture_mono = None
        exception = None
        # 入口事件先于读取 payload 与 JSON 解析写入；缓冲 CSV 避免逐条强制 flush。
        received_writer.writerow({"event": "callback_entry", "frame_id": "",
                                  "callback_entry_monotonic_ns": entry_mono,
                                  "callback_exit_monotonic_ns": "", "message_length": "",
                                  "parse_status": "not_started", "decision_status": "not_started",
                                  "exception_type": "", "exception_message": "",
                                  "decision_aoi_ms": "", "callback_duration_ms": ""})
        try:
            message_length = len(message.data)
            received = stamp()
            result = decode_perception(message.data)
            parse_status = "success"
            frame_id = result.frame_id
            capture_mono = result.capture_monotonic_ns
            selected = select_target(result, args.target_class)
            state = state_from_target(result, selected)
            decision_status = "policy_running"
            action = policy.predict(state)
            status = ("no_target" if not state.target_visible else
                      "target_center" if action == "HOLD" else "target_offset")
            box = "" if selected is None else ",".join(str(v) for v in
                (selected.x1, selected.y1, selected.x2, selected.y2))
            output = stamp()  # 决策结果就绪时刻；不包含后续 JSON 序列化与发布。
            output_mono = time.monotonic_ns()
            payload = String(data=json.dumps({"schema_version": 2, "frame_id": state.frame_id,
                                               "inject_time_unix_sec": result.capture_timestamp,
                                               "inject_monotonic_ns": result.capture_monotonic_ns,
                                               "decision_output_time_unix_sec": output,
                                               "status": status, "action": action,
                                               "target_error": state.target_error,
                                               "selected_box": box}, allow_nan=False))
            publish_call = stamp()
            publish_call_mono = time.monotonic_ns()
            pub.publish(payload)
            publish_complete = stamp()
            publish_complete_mono = time.monotonic_ns()
            callback_complete = stamp()
            callback_complete_mono = time.monotonic_ns()
            decision_status = "decision_ready"
            writer.writerow({"frame_id": state.frame_id, "decision_receive_time_unix_sec": received,
                             "decision_output_time_unix_sec": output,
                             "decision_publish_call_unix_sec": publish_call,
                             "decision_publish_complete_unix_sec": publish_complete,
                             "decision_callback_complete_unix_sec": callback_complete,
                             "decision_receive_monotonic_ns": entry_mono,
                             "decision_output_monotonic_ns": output_mono,
                             "decision_publish_call_monotonic_ns": publish_call_mono,
                             "decision_publish_complete_monotonic_ns": publish_complete_mono,
                             "decision_callback_complete_monotonic_ns": callback_complete_mono,
                             "target_visible": state.target_visible,
                             "status": status, "action": action,
                             "target_error": state.target_error, "selected_box": box})
            decision_status = "completed"
        except Exception as exc:
            exception = exc
            if parse_status == "not_started":
                parse_status = "failed"
            if decision_status == "not_started":
                decision_status = "failed"
            elif decision_status == "policy_running":
                decision_status = "failed"
            elif decision_status == "decision_ready":
                decision_status = "decision_log_failed"
            raise
        finally:
            exit_mono = time.monotonic_ns()
            event = {"event": "callback_exit", "frame_id": frame_id,
                     "callback_entry_monotonic_ns": entry_mono,
                     "callback_exit_monotonic_ns": exit_mono,
                     "message_length": message_length,
                     "parse_status": parse_status,
                     "decision_status": decision_status,
                     "exception_type": type(exception).__name__ if exception else "",
                     "exception_message": str(exception) if exception else "",
                     "decision_aoi_ms": ((entry_mono - int(capture_mono)) / 1e6
                                         if capture_mono else ""),
                     "callback_duration_ms": (exit_mono - entry_mono) / 1e6}
            received_writer.writerow(event)

    serve(args, "decision", TOPIC_DETECTION, String, callback, stream,
          extra_streams=(received_stream,), queue_size=args.decision_sub_queue)
