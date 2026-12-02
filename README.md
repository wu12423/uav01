# UAV Runtime

面向无人系统视觉感知、规则决策与任务调度研究的工程项目。当前版本以 YOLO 检测和规则决策构成 E0 Baseline，在同一 ROS1 感知链路上开展 E1/E2 在线调度比较，并以 E3 离散事件仿真研究 Deadline-aware 策略。

研究目标、阶段边界与目录约定见 [项目概览](08_docs/00_planning/project_overview.md)；按实验运行请从[文档索引](08_docs/README.md)进入。

## 当前实现范围

| 阶段 | 内容 | 当前入口 |
| --- | --- | --- |
| E0 Baseline | 纯 Python 与 ROS1 同步感知—规则决策链路、日志与时延指标。 | [Baseline 运行说明](08_docs/02_baseline/baseline_startup_01.md) |
| E1 FIFO | 真实 ROS1/YOLO 链路中的有界 FIFO 与溢出保护、固定窗口对照。 | [协同实验运行说明](08_docs/03_collaboration/collaboration_startup_01.md) |
| E2 Latest-only | 真实 ROS1/YOLO 链路中的最新等待任务保留策略。 | [协同实验运行说明](08_docs/03_collaboration/collaboration_startup_01.md) |
| E3 Deadline-aware | 基于冻结历史轨迹的单 Worker 离散事件仿真。 | [协同专项实验手册](08_docs/03_collaboration/collaboration_experiment.md) |
| 后续阶段 | 自适应配置、跨平台部署与综合验证。 | 当前保留目录骨架，尚无独立实验实现。 |

## 目录

| 目录 | 用途 |
| --- | --- |
| [00_baseline/](00_baseline/) | Baseline 感知、规则决策、配置及单元测试。 |
| [01_collaboration/](01_collaboration/) | FIFO、Latest-only、Deadline-aware 策略与离散事件仿真。 |
| [02_adaptive/](02_adaptive/) | 后续自适应配置阶段的预留目录。 |
| [03_deployment/](03_deployment/) | 后续跨平台部署阶段的预留目录。 |
| [04_ros1_ws/](04_ros1_ws/) | ROS1 catkin 工作区与 `uav01_ros` 适配节点。 |
| [05_experiments/](05_experiments/) | E0--E3 实验编排、日志校验、指标汇总与分析。 |
| [06_resources/](06_resources/) | 小型样例、当前实验输出与冻结历史证据的本机存放位置。 |
| [07_scripts/](07_scripts/) | 环境、硬件、CUDA/cuDNN 检查及辅助脚本。 |
| [08_docs/](08_docs/) | 项目规划、环境、Baseline 与协同实验文档。 |
| [09_others/](09_others/) | 本机安装包等未归类外部资料；仅保留目录占位文件。 |
| [10_thirdparty/](10_thirdparty/) | 本机克隆的第三方源码、模型及推理引擎；仅保留目录占位文件。 |

## 快速开始

先安装本地包。E3 离线仿真仅依赖三个本地包；E0--E2 的模型推理和在线运行另需安装下列 extras。ROS1 Noetic、`rospy` 和 `cv_bridge` 由系统 ROS 安装提供，不能由 pip extras 替代。

```bash
conda activate dnn01
cd ~/wuprojects/uav01
python -m pip install -e 00_baseline -e 01_collaboration -e 05_experiments
# E0--E2：YOLO 推理与本地视频运行
python -m pip install -e "00_baseline[inference]" -e "05_experiments[online]"
# 生成分析图表时再安装
python -m pip install -e "05_experiments[analysis]"
```

先阅读[环境配置说明](08_docs/01_environment/environment_setup_02.md)，再按需执行 E0 或 E1--E3 文档中的命令。可离线运行的基础检查为：

```bash
python -m unittest discover -s 00_baseline/tests -t . -v
python -m unittest discover -s 01_collaboration/tests -t . -v
python 05_experiments/tests/test_paths_safety.py -v
python -m unittest discover -s 05_experiments/research1/tests -t . -v
```

## 资源与结果边界

- [`06_resources/samples/`](06_resources/samples/) 中的小型视频样例随仓库保留。
- 新实验结果写入 [`06_resources/results/`](06_resources/results/)；该目录不进入 Git。
- [`06_resources/results_old/`](06_resources/results_old/) 保存 E3 所需的冻结历史证据，也不进入 Git。新克隆环境若要运行 E3，必须按 [E3 历史数据恢复说明](06_resources/results_old/E3_RESTORE.md) 恢复并校验相应历史数据。
- [`10_thirdparty/`](10_thirdparty/) 中的模型、第三方源码和推理引擎不进入 Git；请按[环境配置说明](08_docs/01_environment/environment_setup_02.md)获取。

## 项目管理

- 许可证：[MIT License](LICENSE)。
- 交付压缩包：[项目压缩包交付说明](08_docs/07_others/code_packaging.md)。
- Git 提交前请检查 `git status --ignored`，确认构建物、模型、安装包和实验结果未被加入暂存区。
