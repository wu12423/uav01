# 文档索引

本目录保存 UAV Runtime 的规划、环境与实验文档。项目概览和快速入口见[项目根目录 README](../README.md)；本文仅负责按研究阶段导航，不替代代码、配置或实验输出。

## 项目级文档

| 文档 | 用途 |
| --- | --- |
| [项目根目录 README](../README.md) | 项目范围、目录结构、快速开始和资源边界。 |
| [LICENSE](../LICENSE) | MIT 许可证。 |
| [项目压缩包交付说明](07_others/code_packaging.md) | 项目交付包的制作与解压说明。 |
| [项目概览](00_planning/project_overview.md) | 研究目标、阶段划分和工程约定。 |

## 规划与环境

| 分类 | 文档 |
| --- | --- |
| 项目规划 | [项目概览](00_planning/project_overview.md)、[参考仓库](00_planning/reference_repository.md)、[参考文献](00_planning/reference_thesis.md) |
| 环境配置 | [环境配置说明](01_environment/environment_setup_02.md) |

硬件检查报告属于特定机器的本地记录，不作为仓库复现依据，也不纳入正式导航。

## 研究一：Baseline 与协同调度

| 实验阶段 | 文档 | 说明 |
| --- | --- | --- |
| E0 Baseline | [Baseline 文档入口](02_baseline/README.md)、[运行说明](02_baseline/baseline_startup_01.md)、[运行记录与报告](02_baseline/baseline_report_01.md) | 纯 Python 与 ROS1 同步链路、日志和时延指标。 |
| E1/E2 在线调度 | [协同文档入口](03_collaboration/README.md)、[运行说明](03_collaboration/collaboration_startup_01.md) | 真实 ROS1/YOLO 链路中的 FIFO 与 Latest-only 对照。 |
| E3 离线仿真 | [专项实验手册](03_collaboration/collaboration_experiment.md)、[调度与指标说明](03_collaboration/collaboration_guide.md) | 基于冻结历史轨迹的 Deadline-aware 离散事件仿真。 |

E0--E2 的新输出位于项目本机 [`06_resources/results/`](../06_resources/results/)；E3 使用的历史证据位于本机 [`06_resources/results_old/`](../06_resources/results_old/)。两者均不进入 Git，历史结果也不代表当前环境已经完成复现。

## 后续阶段

自适应配置、跨平台部署与综合实验仍处于后续规划阶段。相关代码目录已预留，但尚未建立独立的正式运行文档；阶段边界以[项目概览](00_planning/project_overview.md)为准。

## 文档维护约定

- 新增可运行实验时，同时更新本索引、对应阶段 README 和运行说明。
- 当前入口必须指向活动代码；`archive_snapshots/`、`provenance/source_snapshots/` 和冻结结果仅作为历史证据，不作为当前运行入口。
- 修改输出位置、模型来源或复现实验条件时，优先更新对应运行说明与配置文件，再更新本索引。
