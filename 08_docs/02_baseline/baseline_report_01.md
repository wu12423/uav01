# Baseline 原理与代码导读

本文对应 [`00_baseline/`](../../00_baseline/) 的当前实现，聚焦基础感知、数据结构、目标选择和规则决策。运行与结果检查见[Baseline 运行与复现手册](baseline_startup_01.md)。

## 1. 模块定位与研究作用

Baseline 提供固定、可解释的单帧处理链：YOLO 识别物体，选择指定类别中置信度最高的框，将其水平位置归一化为决策状态，再用固定阈值输出动作。它为后续调度实验提供相同的算法负载和输出语义，使队列策略差异不与感知或决策算法变化混在一起。

Baseline 不负责 ROS 进程管理、实验目录、调度策略或飞控闭环。这些职责分别属于 [`04_ros1_ws/`](../../04_ros1_ws/)、[`05_experiments/`](../../05_experiments/) 和 [`01_collaboration/`](../../01_collaboration/)。

## 2. 基本原理

```mermaid
flowchart LR
    A[输入图像] --> B[YOLODetector.predict]
    B --> C[PerceptionResult<br/>Detection 列表]
    C --> D[select_target<br/>按类别过滤并取最高置信度]
    D --> E[state_from_target<br/>构建 DecisionState]
    E --> F[RulePolicy.predict]
    F --> G[LEFT / HOLD / RIGHT]
```

这里的调用顺序比“YOLO 后直接决策”多出两个必要步骤：目标选择先把多检测框缩减为一个研究目标，状态构建再把像素位置转换为规则可消费的归一化输入。

## 3. 完整数据处理流程

### 3.1 检测

[`YOLODetector`](../../00_baseline/detector.py) 初始化时验证 `image_size`、`confidence`、`device`，确认权重存在，再加载 `ultralytics.YOLO`。`predict(image, frame_id, capture_timestamp)` 对单帧调用模型，并把 Ultralytics 输出转换为项目内的 [`Detection`](../../00_baseline/messages.py)：

- 类别：`class_id`、`class_name`；
- 置信度：`confidence`；
- 边界框：`x1, y1, x2, y2`；
- 可派生水平中心：`center_x = (x1 + x2) / 2`。

返回的 [`PerceptionResult`](../../00_baseline/messages.py) 还保留源 `frame_id`、图像尺寸、源时间戳和 `inference_time_ms`。其中 `inference_time_ms` 是模型 API 调用耗时，不是完整端到端时延。

### 3.2 目标选择与状态构建

[`select_target`](../../00_baseline/messages.py) 只保留 `class_name == target_class` 的检测框，并选择置信度最高者；没有匹配项时返回 `None`。当前实现不做跨帧跟踪、距离估计或多目标联合决策。

[`state_from_target`](../../00_baseline/messages.py) 使用图像半宽归一化水平偏差：

```text
target_error = (target.center_x - image_width / 2) / (image_width / 2)
```

结果裁剪到 `[-1, 1]`：负值表示目标在画面左侧，正值表示在右侧。无目标或图像宽度无效时，`target_visible=False`、`target_error=None`。[`build_decision_state`](../../00_baseline/messages.py) 是“选择目标 + 构建状态”的便利入口；[`process_frame`](../../00_baseline/pipeline.py) 则把选择、状态和策略调用组合为纯函数式单帧流水线。

### 3.3 规则决策

[`RulePolicy`](../../00_baseline/policy.py) 使用阈值 `threshold`，当前默认值为 `0.2`：

| 条件 | 输出 |
| --- | --- |
| 无可见目标，或偏差缺失 | `HOLD` |
| `target_error < -threshold` | `LEFT` |
| `target_error > threshold` | `RIGHT` |
| 其余情况，包括恰好等于边界 | `HOLD` |

`LEFT / HOLD / RIGHT` 只表达研究用离散动作建议。当前代码没有把它映射为姿态、速度、航向角或 PX4 指令。

## 4. 核心数据结构

| 数据结构 | 关键字段 | 语义 |
| --- | --- | --- |
| `InferenceConfig` | `image_size`, `confidence`, `device` | 检测器固定推理配置及输入校验。 |
| `Detection` | 类别、置信度、`xyxy` | 单个 YOLO 检测框。 |
| `PerceptionResult` | `frame_id`, 图像尺寸, `detections`, 时间字段 | 一帧的统一感知输出。 |
| `DecisionState` | `target_visible`, `target_class`, `target_confidence`, `target_error` | 规则策略的最小输入。 |

`capture_timestamp` 用于在进程间传递源时间；ROS 链路还补充 `capture_monotonic_ns`，以同机 `CLOCK_MONOTONIC` 计算跨阶段耗时。两者不应混为视频原始采集时间：当前 replay 的源时间是本轮注入时间。

## 5. 关键代码文件及职责

| 文件 | 职责 |
| --- | --- |
| [`config.py`](../../00_baseline/config.py) | 推理配置与阈值校验。 |
| [`detector.py`](../../00_baseline/detector.py) | 模型加载、单帧推理、Ultralytics 输出适配。 |
| [`messages.py`](../../00_baseline/messages.py) | 数据结构、选框和状态构建。 |
| [`pipeline.py`](../../00_baseline/pipeline.py) | 无 I/O、无 ROS、无调度的单帧组合入口。 |
| [`policy.py`](../../00_baseline/policy.py) | 固定阈值规则。 |
| [`validation.py`](../../00_baseline/validation.py) | 有限数值和范围校验。 |

## 6. 代码调用关系

```mermaid
sequenceDiagram
    participant R as Pure Python/ROS 适配层
    participant D as YOLODetector
    participant M as messages/pipeline
    participant P as RulePolicy
    R->>D: predict(image, frame_id, source_time)
    D-->>R: PerceptionResult
    R->>M: select_target / process_frame
    M->>M: state_from_target
    M->>P: predict(DecisionState)
    P-->>R: LEFT / HOLD / RIGHT
```

Pure Python 运行器直接调用 [`process_frame`](../../00_baseline/pipeline.py)。ROS 节点为保留检测 JSON 协议和逐阶段日志，在决策回调中调用 `select_target`、`state_from_target`、`RulePolicy.predict`，算法语义相同。

## 7. 与 ROS 和协同调度模块的关系

[`uav01_ros.nodes`](../../04_ros1_ws/src/uav01_ros/src/uav01_ros/nodes.py) 负责视频 replay、Topic、OpenCV/ROS 图像转换、检测 JSON 编解码和决策发布。同步模式在 ROS 图像回调内直接执行检测；异步模式把图像任务交给 [`FifoWorker`](../../01_collaboration/fifo_scheduler.py) 或 [`LatestOnlyWorker`](../../01_collaboration/fifo_scheduler.py)，但 Worker 最终仍调用同一 `YOLODetector`。

因此 Baseline 回答“每个被处理的任务产生什么结果”；协同模块回答“任务何时进入服务、哪些任务等待、拒绝或被替换”。调度机制详见[协同调度机制说明](../03_collaboration/collaboration_guide.md)。

## 8. 单元测试

[`00_baseline/tests/`](../../00_baseline/tests/) 覆盖：配置和数值范围、多目标最高置信度选择、无目标 `HOLD`、左右/中心/边界规则，以及 `process_frame` 与原内联流程的一致性。测试命令见[运行手册](baseline_startup_01.md#3-环境准备)。单元测试通过只证明函数行为符合断言，不等于真实模型、视频或 ROS 三进程实验通过。

## 9. 当前实现边界与已知限制

- 目标选择只看类别名与置信度，不含跟踪 ID、遮挡恢复或跨帧平滑。
- 决策只使用水平位置，不使用垂直位置、框面积、深度、速度或飞行器状态。
- YOLO 单帧调用是阻塞的；并行化与队列属于协同层。
- `inference_time_ms` 不含图像解码、ROS 传输、选框、决策和日志写入。
- 默认配置面向 CPU 和示例资源；其他硬件、模型或视频必须重新测量。
- 当前没有相机/飞控闭环、Jetson/TensorRT 或 PX4 控制验证。

