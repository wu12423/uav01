# 研究一：协同交互与任务调度优化

本目录是研究一实验代码的规范位置。`runners/` 包含参数校验、ROS 进程资源采样、ROS/纯 Python CLI 及三进程监管器；`analysis/` 包含 ROS 日志汇总和 AoI 指标；`experiments/` 承载 E0--E3 的专项代码和来源材料；`tests/` 承载研究一回归测试。

可使用的新入口为：

```bash
python -m uav01_experiments.research1.runners.ros_experiment --help
python -m uav01_experiments.research1.runners.pure_python --help
```

实验编号与当前实现的对应关系如下：

| 编号 | 策略/目的 | 当前实现或材料 |
| --- | --- | --- |
| E0 | 同步基线链路 | `legacy_sync` 感知模式。 |
| E1 | 有界 FIFO | `fifo_worker` 感知模式与 E1 分析材料。 |
| E2 | Latest-only | `latest_only` 感知模式与 E2 历史快照。 |
| E3 | 截止期感知调度 | `experiments/E3_deadline/` 中维护的离线仿真和审计。 |

`archive_snapshots/` 与 `provenance/source_snapshots/` 已随所属 E 实验一起迁入，但内容保持原样，作为历史证据而非现行入口。

