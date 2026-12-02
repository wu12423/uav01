# 协同调度机制与代码导读

## 1. 研究背景与问题

单个 YOLO Worker 的服务能力有限。当输入到达速率高于处理速率时，任务会排队：FIFO 可能积累陈旧帧，过小队列会拒绝任务，Latest-only 会主动覆盖旧等待任务。研究问题不是让模型推理本身变快，而是在同一服务能力下决定“处理哪些任务、何时放弃、输出有多新”。

## 2. 研究目标

在固定视频、模型、输入尺寸、负载和环境下，比较：

- 完成数量与有效吞吐量；
- Queue Wait、端到端时延及 P95 尾部；
- AoI（Age of Information）代表的信息新鲜度；
- 拒绝、替换、超时和 Deadline miss；
- 策略的因果性、任务守恒和排空行为。

## 3. 任务输入与服务模型

### 在线任务

ROS 图像回调记录 `scheduler_arrival`，把消息及源帧时间放入线程安全队列。单个非抢占 Worker 依次做图像转换、YOLO 检测和检测发布；运行中的任务不会被取消。队列容量指“等待槽数”，不包含正在执行的任务。

### 离线任务

[`TaskSpec`](../../01_collaboration/task.py) 保存任务 ID、源帧身份、源到达、调度器到达、实际服务时间和来源。策略只接收不含实际服务时间的 [`TaskView`](../../01_collaboration/task.py)，避免用未来真值做准入判断。实际服务由引擎拥有的 `TaskRecord` 保存。

## 4. 有界先进先出调度（FIFO）

在线 [`FifoWorker`](../../01_collaboration/fifo_scheduler.py) 使用 `deque` 和 `Condition`：

1. `enqueue` 在锁内检查是否仍接收任务以及等待队列是否已满；
2. 未满则尾部入队，满则拒绝新任务，返回 `queue_overflow`，不覆盖旧任务；
3. 唯一 Worker 从队首出队，记录排队时间后执行 `processor`；
4. 单任务异常记录为 `processing_error`，Worker 继续处理剩余任务；
5. `drain_and_stop` 先停止接收，再等待队列排空和线程退出。

在线运行默认在 overflow 时触发 ROS shutdown，用于验证满队列保护；这类提前终止数据不是固定窗口对照。`--continue-on-scheduler-overflow` 的 CLI 帮助标为 diagnostic，但其实际语义是继续 replay，并对每个满队列新任务记录 `queue_overflow` 后 reject-new。当前实现允许这种运行在完整窗口、日志校验和排空均通过后成为固定窗口 FIFO 对照；参数本身不自动赋予结果对照资格，判定清单见[研究一专项实验手册](collaboration_experiment.md)。

离线 [`BoundedFifoPolicy`](../../01_collaboration/policies.py) 同样采用 reject-new；名称 `fifo_k4` 中的 `K` 是等待容量。

## 5. 最新等待任务优先保留（Latest-only）

在线 [`LatestOnlyWorker`](../../01_collaboration/fifo_scheduler.py) 继承相同的线程生命周期，但只有一个可替换等待槽：

- Worker 空闲时，新任务进入等待槽并很快被取走；
- Worker 忙且等待槽为空时，新任务占据该槽；
- Worker 忙且已有等待任务时，原子地用新任务替换旧等待任务，记录 `latest_replace_old`；
- 正在执行的任务不可抢占或取消。

因此 Latest-only 最多保留“一个运行中任务 + 一个最新等待任务”。被替换任务终态为 `superseded`，不是处理失败，也不是 Deadline miss。离线 [`LatestOnlyPolicy`](../../01_collaboration/policies.py) 使用相同的一槽替换语义。

## 6. 截止期感知 FIFO（Deadline-aware FIFO）

Deadline-aware 目前只用于离线仿真。不能从名称推断其规则；当前 [`DeadlineAwareFifoPolicy`](../../01_collaboration/policies.py) 有两次可行性判断。

### 到达准入

对到达时刻 `now` 的任务，预测：

```text
predicted_finish = now
                 + running_task_remaining_estimate
                 + sum(queued_task_estimates)
                 + incoming_service_estimate
                 + handoff_estimate
```

若 `predicted_finish > absolute_deadline`，直接 `admission_rejected`；否则再检查等待容量，满则 `queue_full_rejected`，其余按 FIFO 入队。相等时视为可行。

### 服务开始前复检

任务出队时重新估计 `now + service_estimate + handoff_estimate`。若超过绝对 Deadline，终态为 `expired`，Worker 继续检查下一任务；可行才开始非抢占服务。实际完成时刻严格晚于 Deadline 才标记 `completed_late`。

绝对 Deadline 的基准可选：主口径 `source_arrival_time + D`（`e2e`），消融口径 `scheduler_arrival_time + D`。服务估计器只用校准样本和已经完成的任务更新，不可读取当前任务的实际服务时间。

## 7. 在线 Worker 实现

```mermaid
flowchart LR
    A[ROS Image callback] --> B[scheduler_arrival]
    B --> C{在线策略}
    C -->|FIFO 未满| D[FIFO 等待队列]
    C -->|FIFO 已满| E[reject new]
    C -->|Latest-only| F[保留/替换一个等待任务]
    D --> G[单个非抢占 Worker]
    F --> G
    G --> H[YOLODetector]
    H --> I[Detection Topic]
```

[`uav01_ros.nodes.perception`](../../04_ros1_ws/src/uav01_ros/src/uav01_ros/nodes.py) 根据 `--perception-mode` 选择：

| 模式 | 实现 | 用途 |
| --- | --- | --- |
| `legacy_sync` | ROS 回调内同步检测 | E0。 |
| `fifo_worker` | `FifoWorker(capacity, ...)` | E1。 |
| `latest_only` | `LatestOnlyWorker(...)`，等待容量固定为 1 | E2。 |

停止时先注销/停止接收，再排空 Worker；`scheduler_state.json` 记录队列深度、处理/替换/溢出计数、Busy/Idle 和关闭状态。

## 8. 离散事件仿真机制

```mermaid
flowchart TD
    T[TaskSpec 轨迹] --> E[EventEngine 最小堆]
    E --> A[task_arrival]
    A --> P[Policy 准入/替换/拒绝]
    P --> W[SingleWorker 非抢占服务]
    W --> S[service_complete]
    S --> H[handoff_complete]
    H --> M[Task terminal + Metrics]
    S --> SE[ServiceEstimator.observe]
    SE --> P
```

[`EventEngine`](../../01_collaboration/event_engine.py) 不等待墙钟，而是按虚拟毫秒弹出事件。同一时刻优先级为 `service_complete`、`handoff_complete`、`task_arrival`，所以 Worker 会先释放并派发已有队列任务，再处理同刻新到达。仿真结果可快速重复，但只反映输入轨迹、服务模型、handoff 和策略假设，不等同于在线 ROS 运行。

[`ServiceEstimator`](../../01_collaboration/service_estimator.py) 支持 `rolling_p90_n50`、`fixed_mean`、`fixed_p90`、`ewma_alpha_0_1`。主 E3 使用 Rolling P90（窗口 50）；每次真实服务完成后才 `observe`。排队任务估计可为 `frozen`，或在新到达触发时用截至当时的因果历史 `refreshed`。

## 9. 核心代码结构与调用关系

| 文件 | 职责 |
| --- | --- |
| [`fifo_scheduler.py`](../../01_collaboration/fifo_scheduler.py) | 在线 FIFO/Latest-only 线程 Worker。 |
| [`task.py`](../../01_collaboration/task.py) | 离线任务规格、策略视图和引擎记录。 |
| [`event_engine.py`](../../01_collaboration/event_engine.py) | 确定性虚拟事件队列。 |
| [`policies.py`](../../01_collaboration/policies.py) | 离线 FIFO、Latest-only、Deadline-aware。 |
| [`service_estimator.py`](../../01_collaboration/service_estimator.py) | 因果服务时间预测。 |
| [`worker.py`](../../01_collaboration/worker.py) | 虚拟单 Worker、剩余估计与 Busy 时间。 |
| [`simulator.py`](../../01_collaboration/simulator.py) | 事件处理、终态、日志和策略组装。 |
| [`metrics.py`](../../01_collaboration/metrics.py) | 离线任务、Deadline、吞吐、Queue Wait 与 AoI。 |

## 10. 关键指标原理

在线 ROS 与离线仿真字段名称并非完全相同，报告时必须注明来源。

| 指标 | 当前正式口径 |
| --- | --- |
| 信息年龄（AoI） | 输出时刻减当前最新已交付源帧的注入时刻；迟到旧帧不会让“最新源时间”倒退。在线用固定 replay 活动窗口和同机单调时钟；离线用虚拟时间分别统计 active/drain。 |
| P95 时延 | 指定样本分布的 95% 线性插值分位数；必须写明是端到端、AoI 还是 Queue Wait P95。 |
| 排队等待时间（Queue Wait） | 入队到出队/服务开始；在线由单调纳秒事件差计算，离线为 `service_start - scheduler_arrival`。仅对有可计算等待的任务统计。 |
| 有效吞吐量（Effective Throughput） | 在线 `effective_decision_fps = 活动窗口内决策发布数 / 窗口秒数`。离线对应 `total_completed_throughput_fps = 活动窗口内完成数 / 活动窗口秒数`；另有 `on_time_throughput_fps`。 |
| 完成比例（Completion Ratio） | 离线 `final_completion_ratio = completed / scheduler_arrival_count`，完成包含按时和迟到，通常在排空结束后计算。在线用窗口内完成比例时，应明确采用 `decision_count_in_window / active_input_count` 或其补集字段。 |
| 截止期违约率（Deadline Miss Rate） | 正式离线字段 `deadline_miss_rate_completed = completed_late / completed`。`late_completion_fraction_of_arrivals = completed_late / arrivals` 是不同分母；拒绝、过期、替换不计为“已完成任务 miss”，需另报 discard 各项。 |

完成任务多不代表信息新鲜；AoI 低也可能以大量替换为代价；平均时延低不能替代 P95 尾部检查。比较时至少同时报告吞吐/完成比例、AoI、Queue Wait、尾时延及丢弃分类。

## 11. 单元测试

[`test_fifo_scheduler.py`](../../01_collaboration/tests/test_fifo_scheduler.py) 覆盖 FIFO 顺序、满队列 reject-new、Latest-only 替换和排空；[`test_simulator.py`](../../01_collaboration/tests/test_simulator.py) 覆盖事件顺序、容量、Deadline 两次判断、因果估计、handoff、窗口/排空、任务守恒和 AoI 旧帧不回退。

```bash
python -m unittest discover -s 01_collaboration/tests -t . -v
```

测试通过不等于 E1/E2 在线实验或 E3 全矩阵复现完成。

## 12. 当前实现边界与限制

- 在线只有单 Worker、非抢占 FIFO/Latest-only；没有在线 Deadline-aware、优先级队列或多 Worker。
- 仿真只建模给定到达、服务、handoff；不自动模拟 ROS 序列化、GPU 竞争或系统抖动之外的新因素。
- Deadline 预测是统计估计，不是硬实时保证；可能准入后迟到，也可能提前拒绝。
- E3 的 105 FPS 是历史实测完整服务轨迹；120 FPS 到达来自历史运行，但逐任务服务时间是实测完成样本的确定性 bootstrap 合成，不能写成完整实测轨迹。
- 历史结果与源码快照属于当时版本；当前正式源码需要重新运行才能声明复现。

