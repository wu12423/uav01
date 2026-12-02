# 协同调度文档

本目录说明研究一的任务协同与调度机制，以及 E1--E3 专项实验。正式调度与仿真代码位于 [`01_collaboration/`](../../01_collaboration/)；文档目录编号 `03` 与代码目录编号 `01` 分属不同层次。

## 研究定位与边界

- [Baseline 文档](../02_baseline/README.md) 解释 YOLO、目标状态和规则决策；本目录不重复展开基础算法。
- [`01_collaboration/`](../../01_collaboration/) 实现在线 `FifoWorker`、`LatestOnlyWorker` 和离线虚拟时间仿真。
- [`04_ros1_ws/`](../../04_ros1_ws/) 把在线 Worker 接入 ROS 感知节点；当前在线节点没有 Deadline-aware 模式。
- [`05_experiments/research1/`](../../05_experiments/research1/) 负责编排、日志、指标和 E0--E3 实验材料。

在线调度使用真实线程、真实时钟和实际 YOLO 服务；离线仿真使用历史/构造的到达与服务轨迹，在虚拟时间中重复比较策略，不启动 ROS 或模型。

## 阅读顺序

1. [协同调度机制与代码导读](collaboration_guide.md)：理解 FIFO、Latest-only、Deadline-aware 和指标口径。
2. [协同调度实验运行说明](collaboration_startup_01.md)：运行 E1/E2 在线 FIFO 与 Latest-only 实验、检查结果资格。
3. [研究一专项实验手册](collaboration_experiment.md)：设计和运行容量分析、E1、E2、E3。
4. E0 同步基线的详细运行步骤见 [Baseline 运行手册](../02_baseline/baseline_startup_01.md)。

历史结果位于 [`06_resources/results_old/research1/`](../../06_resources/results_old/research1/)，均为只读证据，不自动代表当前版本已复现。

