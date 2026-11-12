# Baseline 当前代码讲解

## 1. 版本范围

本文只解释当前 [00_baseline/](../../00_baseline/) 中的纯 Python 代码。它具备从图片或视频帧调用 Ultralytics YOLO、选择目标、执行规则决策并写 CSV 的程序结构。当前 [资源目录](../../06_resources/)没有配置所指向的模型和输入文件，因此不能据此断言完整推理已在当前工作区运行通过；[ROS 工作空间源码目录](../../04_ros1_ws/src/)也没有 Baseline 功能包。

当前代码没有 ROS Topic、IPC、PPO/DDPG、动作执行、环境反馈或 Jetson/TensorRT 后端。规则输出的 `LEFT`、`HOLD`、`RIGHT` 是**动作建议字符串**，不会驱动无人机。正式 Baseline 的目标和后续阶段见 [概述](baseline_overview.md)。

## 2. 代码与数据流

| 文件 | 当前职责 |
|---|---|
| [配置文件](../../00_baseline/configs/baseline.yaml) | 指定模型、输入、置信度、目标类别、规则阈值和输出路径 |
| [运行入口](../../00_baseline/scripts/run_pipeline.py) | 读取配置和图像，连接检测、状态、决策与日志 |
| [检测器](../../00_baseline/perception/yolo_detector.py) | 加载 Ultralytics 权重，对每帧推理并转换检测框 |
| [数据结构](../../00_baseline/common/messages.py) | 定义 `Detection`、`PerceptionResult`、`DecisionState`，构造决策状态 |
| [规则策略](../../00_baseline/decision/rule_policy.py) | 根据目标是否可见及水平偏差返回动作建议 |
| [规则测试](../../00_baseline/tests/test_rule_policy.py) | 覆盖偏左、居中、偏右和目标缺失的策略分支；文件存在不代表本轮运行了测试 |

```text
配置 + 图片或视频文件
  → OpenCV 读取 BGR 图像
  → YOLODetector.predict()：Ultralytics 推理
  → PerceptionResult：原图尺寸、检测框、推理耗时
  → build_decision_state()：按类别选择目标、计算水平偏差
  → RulePolicy.predict()：LEFT / HOLD / RIGHT
  → 终端输出 + CSV；可选保存标注图
```

## 3. 各环节实际行为

### 3.1 输入与配置

[配置文件](../../00_baseline/configs/baseline.yaml)目前指向 `06_resources/models/yolo26n.pt` 和 `06_resources/samples/input.jpg`，设置 `image_size: 640`、`device: cpu`、`confidence: 0.25`、目标类别 `person`、水平偏差阈值 `0.2`，默认不保存标注图。这些是**配置值**；模型和样例文件当前不存在。

[运行入口](../../00_baseline/scripts/run_pipeline.py)可通过 `--config` 指定配置、通过 `--source` 覆盖输入路径。`iter_frames()` 先尝试把输入作为图片读取；成功则只产生第 0 帧。否则尝试用 `cv2.VideoCapture` 逐帧读取视频，并从 0 开始编号。视频路径有代码支持，当前没有对应的运行证据。

### 3.2 检测与状态

[检测器](../../00_baseline/perception/yolo_detector.py)在初始化时检查模型文件，并调用 `ultralytics.YOLO()` 加载。每帧使用 `model.predict()`，传入尺寸、置信度和设备；从输出读取类别 ID、类别名、置信度和 `xyxy` 原图像素坐标。它用 `perf_counter()` 记录整次 `predict()` 调用的耗时，并且每帧调用 `result.plot()` 生成最近一张标注图，即使配置关闭了保存。

[状态构造函数](../../00_baseline/common/messages.py)只保留类别名等于配置目标类别的检测，并选取其中**置信度最高**的一个。水平偏差为 `(目标框中心 x - 图像中心 x) / 图像半宽`，再限制到 `[-1, 1]`；负值表示目标在左侧。无匹配目标或图像宽度无效时，`target_visible=False`，偏差为空。当前规则没有使用纵向位置、多目标轨迹或目标距离。

### 3.3 规则与输出

[规则策略](../../00_baseline/decision/rule_policy.py)在目标不可见或偏差为空时输出 `HOLD`；偏差严格小于 `-0.2` 输出 `LEFT`，严格大于 `0.2` 输出 `RIGHT`，其余输出 `HOLD`。阈值由配置传入，初始化时拒绝负值。

[运行入口](../../00_baseline/scripts/run_pipeline.py)把源路径、帧号、目标状态、动作、推理/决策/总耗时写入 CSV。每次运行以写入模式打开日志，因此**会覆盖同一路径的旧 CSV**。CSV 不含所有检测框坐标，也不记录模型及输入哈希。`capture_timestamp` 在程序开始处理该帧时由 `time.time()` 生成，并非相机硬件采集时间；耗时则使用单调的 `perf_counter()`。只有 `save_annotated: true` 时才把标注图写入输出目录。

## 4. 使用前提与当前限制

若要运行，需先准备与配置相符的 YOLO 权重和输入文件，并在所用 Python 环境中具备 `cv2`、`yaml`、`ultralytics` 及其推理依赖。入口使用包内相对导入，应从项目根目录以模块方式调用，例如：

```bash
cd ~
python -m 00_baseline.scripts.run_pipeline
```

这只是调用方式示例；当前缺少模型与输入，不能直接得到完整推理结果。若准备多轮实验，应为每轮配置独立日志路径，记录模型、输入和环境版本，再核对实际输出。后续接入 ROS、任务反馈或目标端部署时，应另行确定消息接口、源帧时间语义与验证条件。
