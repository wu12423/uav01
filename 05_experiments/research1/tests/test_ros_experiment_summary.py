"""验证 ROS 实验日志按源帧编号汇总时的缺失决策处理。"""

# 标准库模块：分别用于构造和读取 CSV、解析 JSON 汇总结果、创建临时目录及编写单元测试。
import csv
import json
import tempfile
import unittest
from pathlib import Path

# 被测对象：汇总 ROS 实验各阶段日志，并生成逐帧明细和整体统计。
from uav01_experiments.research1.analysis.summary import summarize


class SummaryTest(unittest.TestCase):
    """验证输入、感知与决策日志的关联和汇总结果。"""

    def test_published_frame_without_decision_is_retained(self):
        """发布端记录的帧即使没有决策输出，也保留在逐帧汇总中。

        同时核对 ``no_target`` 与 ``no_decision`` 的区别，以及已有决策帧
        从发布到决策输出的 P50 时延。
        """
        # 临时目录使测试数据与仓库文件隔离；上下文退出后目录会自动清理。
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)

            def write(name, values):
                """写出模拟节点日志的 CSV。

                :param name: 输出目录中的 CSV 文件名。
                :param values: 各行字段组成的非空字典列表。
                """
                with (output / name).open("w", newline="") as stream:
                    # 字段从首条记录推导，保持测试数据精简，同时确保 DictWriter 有确定列顺序。
                    writer = csv.DictWriter(stream, fieldnames=list(values[0]))
                    writer.writeheader()
                    writer.writerows(values)

            # 输入日志是发布侧记录，代表本轮实际发布的全部帧，是逐帧汇总的左表。
            # frame_id 为从 0 开始的源帧编号，跨 CSV 按这个编号关联，而不按行号或时间排序关联。
            # 视频时间表示素材中的位置；注入时间和发布时间属于本轮运行的 Unix 时钟。
            # 第三个输入的 frame_id 为 2，后续不会出现在感知和决策日志中。
            write("inputs.csv", [
                {"frame_id": i, "video_time_sec": i / 10,
                 "inject_time_unix_sec": i + 1, "publish_time_unix_sec": i + 1.01}
                for i in range(3)])

            # 感知侧仅处理 frame_id 为 0、1 的输入。时间字段依次标记回调入口、
            # 检测器调用前后和感知结果发布前；与输入发布时间使用同一时钟口径。
            # detection_count 分别为 1、0，模拟一帧有检测框、一帧没有检测框。
            write("perception.csv", [
                {"frame_id": i, "receive_time_unix_sec": i + 1.02,
                 "inference_start_unix_sec": i + 1.03, "inference_end_unix_sec": i + 1.05,
                 "perception_publish_time_unix_sec": i + 1.06, "detection_count": 1 - i}
                for i in range(2)])

            # 决策侧也只输出前两帧：帧 0 有目标且居中，帧 1 已处理但没有目标。
            # 两者动作都是 HOLD，但 status 含义不同；帧 2 则完全没有决策记录。
            # 空的 target_error 和 selected_box 模拟当前测试不检查的可选字段。
            write("decisions.csv", [
                {"frame_id": i, "decision_receive_time_unix_sec": i + 1.07,
                 "decision_output_time_unix_sec": i + 1.08,
                 "target_visible": i == 0, "status": "target_center" if i == 0 else "no_target",
                 "action": "HOLD", "target_error": "", "selected_box": ""}
                for i in range(2)])

            # 独立检测交接事件：两个结果都发布、进入回调并成功解析；第三个输入没有感知结果。
            write("detection_publish_events.csv", [
                {"frame_id": i, "event": event, "time_monotonic_ns": i * 1000 + offset}
                for i in range(2) for event, offset in (("publish_call", 10), ("publish_return", 20))])
            receive_events = []
            for i in range(2):
                entry = i * 1000 + 30
                receive_events.extend([
                    {"event": "callback_entry", "frame_id": "",
                     "callback_entry_monotonic_ns": entry, "callback_exit_monotonic_ns": "",
                     "message_length": "", "parse_status": "not_started",
                     "decision_status": "not_started", "exception_type": "",
                     "exception_message": "", "decision_aoi_ms": "", "callback_duration_ms": ""},
                    {"event": "callback_exit", "frame_id": i,
                     "callback_entry_monotonic_ns": entry,
                     "callback_exit_monotonic_ns": entry + 50, "message_length": 100,
                     "parse_status": "success", "decision_status": "completed",
                     "exception_type": "", "exception_message": "",
                     "decision_aoi_ms": "", "callback_duration_ms": 0.05}])
            write("detection_received.csv", receive_events)

            # 调用真实汇总函数，预期生成 frames.csv 和 summary.json。
            summarize(output)

            # 逐帧明细以 inputs.csv 为基准，按源帧编号拼接各阶段字段。
            # csv.DictReader 将所有单元格读作字符串；缺失的决策字段在输出中为空字符串。
            with (output / "frames.csv").open(newline="") as stream:
                rows = list(csv.DictReader(stream))

            # 明确区分：目标居中、已决策但无目标、输入存在却没有决策输出。
            self.assertEqual([r["status"] for r in rows],
                             ["target_center", "no_target", "no_decision"])
            # 没有决策的帧，其决策时间字段应为空，而不是伪造时间或沿用其他帧的值。
            self.assertEqual(rows[2]["decision_output_time_unix_sec"], "")

            # 解析整体统计 JSON，核对无决策帧数和发布到决策的端到端时延。
            summary = json.loads((output / "summary.json").read_text())
            self.assertEqual(summary["no_decision_count"], 1)
            # 两条已有决策的延迟均为 (i + 1.08) - (i + 1.01) = 0.07 秒。
            # 因此按汇总函数的线性插值分位数算法，P50 为 70 毫秒；无决策的帧 2 不参与计算。
            self.assertAlmostEqual(summary["publish_to_decision_p50_ms"], 70)
            # 旧格式没有单调时钟阶段戳；新口径指标必须保持不可计算，不能伪造零。
            self.assertEqual(summary["measurement_clock"], "legacy Unix wall clock")
            self.assertIsNone(summary["end_to_end_latency_p50_ms"])
            self.assertIsNone(summary["perception_service_p50_ms"])
            handoff = summary["detection_handoff"]
            self.assertEqual(handoff["counts"]["detection_publish_call_count"], 2)
            self.assertEqual(handoff["counts"]["decision_callback_entry_count"], 2)
            self.assertEqual(handoff["counts"]["detection_json_parse_success_count"], 2)
            self.assertEqual(
                handoff["counts"]["published_without_correlated_callback_exit_count"], 0)
            with (output / "handoff_frames.csv").open(newline="") as stream:
                handoff_rows = list(csv.DictReader(stream))
            self.assertEqual([row["decision_callback_entered"] for row in handoff_rows],
                             ["True", "True", "False"])


if __name__ == "__main__":
    # 支持直接执行本文件时运行 unittest；作为包导入时不会自动启动测试。
    unittest.main()
