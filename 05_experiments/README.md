# UAV01 实验层

本目录负责实验编排、运行监管、记录、指标和分析，不重复实现基础感知、调度算法或 ROS 通信。

## 当前布局

- `common/`：已被确认跨研究复用的路径解析和实验 I/O；这是规范实现位置。
- `research1/`：协同交互与任务调度优化；其 `runners/`、`analysis/`、`experiments/` 和 `tests/` 分别承载运行器、分析、编号实验和研究一测试。
- `research2/`、`research3/`：后续研究内容的明确预留，不含未确定的实验方案或算法实现。
- 顶层运行器、汇总与指标模块：兼容入口；实现本体已迁入 `research1/`。

`paths.py`、`experiment_io.py`、`config.py`、`resource_monitor.py`、运行器、汇总与指标模块仍保留为兼容导入入口；新代码应从 `uav01_experiments.common` 或 `uav01_experiments.research1` 的规范模块导入。

实验结果必须置于 [`06_resources/results/`](../06_resources/results/) 下的独立目录；不得写入只读历史数据根 [`06_resources/results_old/`](../06_resources/results_old/)。

## Python 依赖

`uav01-experiments` 的 E3 离散事件仿真只使用 Python 标准库和本项目的 Baseline、协同包。需要本地视频/ROS 运行器时安装 `online` extra（OpenCV、PyYAML）；需要生成图表时安装 `analysis` extra（Matplotlib）。安装命令和 ROS 系统依赖边界见项目根目录的[快速开始](../README.md#快速开始)。
