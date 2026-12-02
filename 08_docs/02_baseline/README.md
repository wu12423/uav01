# Baseline 文档

本目录说明 UAV01 的基础感知与规则决策，以及两种 Baseline 复现方式。正式算法代码位于 [`00_baseline/`](../../00_baseline/)；本目录编号 `02` 与代码目录编号 `00` 分属文档层和代码层，不应混淆。

## 职责边界

- [`00_baseline/`](../../00_baseline/)：YOLO 单帧检测、目标选择、状态构建与 `LEFT / HOLD / RIGHT` 规则决策。
- [协同调度文档](../03_collaboration/README.md)：解释 FIFO、Latest-only、Deadline-aware、在线 Worker 与离散事件仿真。
- [`04_ros1_ws/`](../../04_ros1_ws/)：将图像、检测结果和决策接入 ROS1 Topic。
- [`05_experiments/`](../../05_experiments/)：运行编排、日志、指标与结果分析；不重复实现 Baseline 算法。

规则动作是研究用状态建议，不是 PX4、MAVROS 或真实飞行器控制量。

## 阅读顺序

1. [Baseline 运行与复现手册](baseline_startup_01.md)：运行 Pure Python 或 E0 ROS `legacy_sync`，并检查输出；其中说明了感知、规则决策和输出日志的入口。
2. 若要研究异步队列与时效性，再读[协同调度文档](../03_collaboration/README.md)。

## 入口

| 类型 | 位置 |
| --- | --- |
| 默认配置 | [`00_baseline/configs/baseline.yaml`](../../00_baseline/configs/baseline.yaml) |
| Pure Python 运行器 | [`05_experiments/research1/runners/pure_python.py`](../../05_experiments/research1/runners/pure_python.py) |
| ROS 运行器 | [`05_experiments/research1/runners/ros_experiment.py`](../../05_experiments/research1/runners/ros_experiment.py) |
| 示例视频 | [`06_resources/samples/baseline_video.mp4`](../../06_resources/samples/baseline_video.mp4) |
| 默认模型 | [`10_thirdparty/ultralytics/yolo26n.pt`](../../10_thirdparty/ultralytics/yolo26n.pt) |
| 历史结果（只读） | [`06_resources/results_old/research1/E0_baseline/`](../../06_resources/results_old/research1/E0_baseline/) |

