# Baseline 运行说明

## 1. 说明

本文记录 Baseline 实验运行步骤。该部分实验包括：基础 Baseline 运行实验、基于 ROS1 链路的 Baseline 运行实验。

| Baseline 实验 | 实验链路 | 实验目的 |
| :---: | :---: | :---: |
| 基础实验 | 图片/视频 → `YOLODetector` → 目标选择与状态构建 → `RulePolicy` → 逐帧 CSV | 验证 Baseline 独立算法运行，检查模型加载、检测、目标选择、规则决策和逐帧耗时 |
| 基于 ROS1 链路实验 | replay → perception 同步回调 → detection Topic → decision → 汇总 | 验证基于 ROS1 链路的 Baseline 运行，并增加链路时延检测 |

## 2. 资源准备

Baseline 需要的检测目标资源在[`06_resources/samples`](../../06_resources/samples/)目录下。


## 3. 环境准备

环境搭建见文档[`environment_setup_02.md`](../01_environment/environment_setup_02.md) 。

先激活目标运行环境，并进入项目目录：

```bash
conda activate dnn01
```

```bash
cd ~/wuprojects/uav01
```

本实验将各部分实验打包成 Python 包：

```bash
python -m pip install -e 00_baseline -e 01_collaboration -e 05_experiments
```

检查依赖安装情况：

```bash
python -c 'import cv2, torch, ultralytics, uav01_baseline, uav01_collaboration, uav01_experiments; print("Python environment OK")'
```

```bash
python -m pip check
```

运行基础单元测试：

```bash
python -m unittest discover -s 00_baseline/tests -t . -v
```

## 4. 基础 Baseline 实验运行

默认配置见 [`baseline.yaml`](../../00_baseline/configs/baseline.yaml)。为避免覆盖既有运行，命令中仍显式指定一个带时间戳的新输出目录：

```bash
python -m uav01_experiments.research1.runners.pure_python --config 00_baseline/configs/baseline.yaml --output "06_resources/results/research1/E0_baseline/pure_$(date +%Y%m%d_%H%M%S)"
```

## 5. 基于 ROS1 链路的 Baseline 实验运行步骤

在当前终端 (1) 中加载并保持 `roscore` 运行：

```bash
roscore
```

新建终端 (2) ，先激活 `dnn01` Conda 环境：

```bash
conda activate dnn01
```

进入项目目录：

```bash
cd ~/wuprojects/uav01
```

检测环境：

```bash
python -c 'import cv2, torch, ultralytics, rospy, rosgraph, uav01_ros, uav01_experiments; from cv_bridge import CvBridge; print("E0 environment OK")'
```

检测 ROS 状态：

```bash
python -c 'import rosgraph; assert rosgraph.is_master_online(), "ROS master unavailable"; print("ROS master OK")'
```

由运行器监管 replay、perception、decision 三个进程：

```bash
OUT="06_resources/results/research1/E0_baseline/legacy_sync_$(date +%Y%m%d_%H%M%S)"
```

```bash
python -m uav01_experiments.research1.runners.ros_experiment run --config 00_baseline/configs/e0_ros.yaml --output "$OUT"
```

```bash
python -m uav01_experiments.research1.runners.ros_experiment summarize --output "$OUT"
```

`--loop-video` 必须与 `--duration` 同用。`legacy_sync` 在图像回调中同步执行 YOLO；`--scheduler-capacity` 在该模式下不参与应用层 Worker 调度，保留为统一 CLI 参数。运行器会再次检查 ROS Master；若 Master 不在线，会在 `run_status.json` 中记录失败并退出。

## 6. 参数及配置说明

| 参数 | 含义 | 默认/示例 |
| --- | --- | --- |
| `image_size` / `--image-size` | YOLO 输入尺寸。 | 配置为 `320`；CLI 默认 `640`。 |
| `confidence` / `--confidence` | 检测置信度下限。 | `0.25`。 |
| `device` / `--device` | Ultralytics 设备标识。 | `cpu`。 |
| `target_class` / `--target-class` | 目标类别名，精确匹配模型类别名。 | `person`。 |
| `target_error_threshold` / `--threshold` | 规则动作的归一化水平阈值。 | `0.2`。 |
| `--fps` | replay 注入频率，不是视频原始采集率。 | 示例 `15`。 |
| `--duration` | 固定活动窗口秒数。 | 示例 `20`。 |

正式对照必须固定视频、模型哈希、输入尺寸、置信度、设备、目标类别、阈值、帧率、时长和运行环境。

## 7. 实验输出目录和文件

### Pure Python

| 文件 | 主要内容 |
| --- | --- |
| `config.json` | 生效配置、输入/模型路径及来源信息。 |
| `run_status.json` | `state`、帧数、起止时间和错误。 |
| `pure_python.csv` | 每帧目标状态、动作、模型/检测器/决策/总耗时。 |

### ROS E0

| 文件 | 主要内容 |
| --- | --- |
| `inputs.csv` | 注入、发布、抖动、视频循环和源帧编号。 |
| `perception_received.csv`, `perception.csv` | 感知接收、转换、YOLO、发布及检测数。 |
| `decisions.csv` | 目标可见性、状态、动作、偏差和所选框。 |
| `resources.csv` | 各进程资源采样。 |
| `replay_state.json`, `run_status.json` | 观察窗口和运行状态。 |
| `frames.csv` | 按 `frame_id` 左关联的逐帧结果，包括无决策输入。 |
| `summary.json`, `validation.json`, `report.md` | 汇总、日志完整性与可读报告。 |

`scheduler_events.csv` 与 `scheduler_state.json` 主要出现在 E1/E2 异步模式；E0 `legacy_sync` 不应期待应用层 Worker 队列指标。

## 8. Baseline 指标解释

| 指标 | 当前口径 |
| --- | --- |
| `input_count` / `input_fps` | 输入帧数；输入 FPS 由连续发布时间计算。 |
| `perception_completed_count` | 有完整感知记录的帧数。 |
| `decision_count` | 产生规则决策的帧数。 |
| `detection_count` | 单帧 YOLO 输出框数，不等同于目标可见数。 |
| `target_visible_count` / 动作计数 | 选中目标及规则输出分布。 |
| `model_call_ms` / `yolo_api_time_ms` | YOLO 模型 API 耗时。 |
| `detector_call_ms` | 检测器封装调用耗时。 |
| `decision_execution_ms` | ROS 决策回调入口到结果就绪；Pure Python 使用 `decision_time_ms`。 |
| `end_to_end_latency_ms` | 同机单调时钟下，输入注入到决策结果就绪。 |
| `effective_decision_fps` | 固定观察窗口内的决策发布速率。 |

AoI 和排队指标在协同实验中更重要，详见[研究一专项实验手册](../03_collaboration/collaboration_experiment.md)；本篇只把端到端时延和有效输出作为 E0 可比基线。

## 9. 结果检查与复现要求

1. `run_status.json.state` 应为 `completed`；Pure Python 还应有非零 `frame_count`。
2. ROS 汇总的 `validation.valid` 应为 `true`，`comparison_eligible` 应为 `true`。
3. 核对 `config.json` 的资源路径、模型/输入来源、负载和参数；不要只凭目录名判断条件。
4. 检查输入、感知、决策数量及无决策帧；不得删除失败或缺失行后再报告完成率。
5. 正式复现应使用独立新目录、记录软件/硬件环境并至少重复运行；Smoke Test 与单元测试单独标记。
6. [`06_resources/results_old/research1/E0_baseline/`](../../06_resources/results_old/research1/E0_baseline/) 是历史证据，不代表当前代码与当前环境已重新复现。

## 10. 常见问题排查

| 现象 | 检查 |
| --- | --- |
| `No module named uav01_*` | 在实际运行的 Python 环境执行三个 `pip install -e`，再检查 `which python`。 |
| `No module named cv2/torch/ultralytics` | 当前解释器不是完整推理环境；不要改用一个缺依赖的环境勉强运行。 |
| `/opt/ros/noetic/setup.bash` 不存在 | 当前系统没有可加载的 ROS Noetic；按公共环境说明准备 Ubuntu 20.04/Noetic 环境。 |
| `rospy` / `cv_bridge` 在 `dnn01` 导入失败 | 确认先 source ROS；再按公共环境说明第 11 章检查 ROS Python 路径与 NumPy ABI。 |
| `ROS master unavailable` | 在另一个已加载 Noetic 的终端启动 `roscore`，并保持运行。 |
| `devel/setup.bash` 不存在或 `rospack` 找不到 `uav01_ros` | 按第 3 节用干净 ROS shell 重建，再重新 source 工作空间。 |
| CMake 找不到 `em` | Catkin 误用了 Conda Python；用系统 `/usr/bin/python3` 构建。 |
| 输出路径被拒绝 | `--output` 必须位于 `06_resources/results/`，且使用新目录。 |
| 模型或视频找不到 | 核对配置文件中的项目相对路径，以及对应资源是否存在。 |
| 日志汇总失败 | 查看 `validation.json`，先修复重复帧、时间倒序、字段缺失或跨阶段关联问题。 |

