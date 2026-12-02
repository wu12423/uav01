# 研究一专项实验手册

本文覆盖容量分析、E1 FIFO、E2 Latest-only 与 E3 Deadline 离线仿真。

## 1. 实验目的与总体设计

研究一用同一感知与规则决策链，逐步增加输入负载并改变任务保留策略，观察吞吐量、完成比例、Queue Wait、尾时延和 AoI 的权衡。在线 E1/E2 运行真实 ROS 与 YOLO；离线 E3 固定任务轨迹，在虚拟时间中比较策略与 Deadline 条件。

## 2. 实验体系及编号

| 实验 | 主要目的 | 当前正式方式与状态 |
| --- | --- | --- |
| E0 | 同步基础运行基准 | ROS `legacy_sync`；有历史结果，当前环境本轮未复跑。 |
| E0.5 / 容量分析 | 确定输入负载与服务能力边界 | 历史容量扫描材料存在；当前源码无独立 CLI，使用 ROS 运行器改变 `--fps`。 |
| E1 | 有界先进先出调度（FIFO）与容量影响 | 在线 `fifo_worker`；历史包含过载与 K=1/4/16/64/512 对照。 |
| E2 | 最新等待任务优先保留（Latest-only）的新鲜度/完成率权衡 | 在线 `latest_only`；历史含与 FIFO K=1/4/16/512 的正式对照。 |
| E3 | 截止期感知 FIFO（Deadline-aware FIFO）比较 | 离线 `DiscreteEventSimulator`；当前正式 CLI 可运行 D1.2.1 矩阵/子集。 |

`archive_snapshots/`、`provenance/source_snapshots/` 和 [`06_resources/results_old/`](../../06_resources/results_old/) 中的源码均为历史快照，不是当前入口。

## 3. 实验变量和控制条件

### 研究变量

- 在线：`perception_mode`、FIFO `scheduler_capacity`、输入 `fps`。
- 离线：policy、等待容量、Deadline、Deadline 基准、handoff、服务估计器、服务倍率、排队估计模式。

### 必须控制

E1/E2 至少保持以下条件一致：

| 条件 | 控制要求 |
| --- | --- |
| 输入 | 同一视频文件和哈希、相同循环方式、相同源帧顺序。 |
| 模型 | 同一权重和哈希、`image_size`、`confidence`、`device`。 |
| 负载 | 相同 replay FPS、活动时长和重复次数。 |
| 通信 | 相同 image/detection/decision pub/sub queue。 |
| 决策 | 同一 `target_class` 与阈值。 |
| 环境 | 同一主机、Python/ROS/依赖版本；记录资源状态并交错运行策略顺序。 |
| 输出 | 每轮独立新目录；保留失败、短测和正式运行的身份。 |

不同条件下的结果不能因目录名相似而直接合并。优先比较 `config.json`、输入/模型哈希、运行状态与观察窗口。

## 4. 实验输入数据与来源

- 在线 E0--E2 默认使用 [`baseline_video.mp4`](../../06_resources/samples/baseline_video.mp4) 和 [`yolo26n.pt`](../../10_thirdparty/ultralytics/yolo26n.pt)，实际运行以 `config.json` 为准。
- E3 的到达轨迹来自 [`E1-A.2 FIFO 过载历史正式运行`](../../06_resources/results_old/research1/E1_scheduling/fifo_overload/e1a_2_fifo_overload_20261124/formal/)；服务估计器校准来自归档的 E3-D1.1 `service_run_1`。
- 105 FPS 三轮要求输入数、Scheduler 到达数和服务记录完整；代码不完整即拒绝构造。
- 120 FPS 保留历史到达轨迹，但为每个任务从 9,502 个历史已完成 120 FPS 服务样本中按源视频帧分层、有放回、固定种子 bootstrap 服务时间。它是合成逐任务服务轨迹，不是完整实测服务轨迹。
- 历史 120 FPS 三轮存在 1、2、0 个 input→Scheduler ingress 缺帧；未到达调度器的帧不进入策略分母。

真实 120 FPS 完整服务轨迹补采尚未执行，必须标记为待补充。旧文档中“120 FPS 实测服务轨迹”的笼统说法不准确。

## 5. 在线调度实验运行

### 5.1 准备

依赖、ROS 环境、包安装和输出根检查见 [Baseline 运行手册](../02_baseline/baseline_startup_01.md#3-环境准备)。2026-12-01 的本次 Codex shell 未发现 `/opt/ros/noetic`；这不是对用户其他 WSL 终端的永久判断。以下在线命令已按当前 CLI 和源码核对，但本轮未执行。

先定义共同参数，分别运行不同策略到独立目录。下面用 105 FPS、30 秒演示过载条件；正式矩阵应在实验计划中预先固定负载、重复数和运行顺序。

### 5.2 E1-A：FIFO 溢出保护实验

目的仅是验证“等待队列满时拒绝新任务并触发保护性停机”。使用下一节 E1-B 的命令，但**删除** `--continue-on-scheduler-overflow`。首次 `queue_overflow` 时，`FifoWorker` 返回 reject-new；ROS 节点写入 `scheduler_events.csv` 和 `perception_error.json`，随后调用 `rospy.signal_shutdown`。Supervisor 会检测错误、停止 replay，并把 `run_status.json.state` 写为 `failed`。

应检查：`perception_error.json.status=queue_overflow`、`scheduler_state.json.queue_overflow_count >= 1`、`run_status.json.state=failed`。由于 replay 通常停在 `running` 状态，`validation.json` 会报告观察窗口不完整，`summary.json.status=invalid_logs`；即使部分任务被排空，也只能证明溢出保护生效，不能与完整 30 秒 Latest-only 运行比较吞吐量、完成比例或 AoI。

### 5.3 E1-B：FIFO 固定窗口对照实验

当前实现支持固定窗口 reject-new：显式启用 `--continue-on-scheduler-overflow` 后，满队列任务仍被拒绝并逐项记录为 `queue_overflow`，但不会因此关闭 ROS；replay 可继续到固定窗口结束，已入队任务随后排空。CLI 帮助把该参数标为 diagnostic，因此报告中必须说明这一运行方式及拒绝语义；是否属于正式对照由运行结果判定，而不是由参数名称或历史用法判定。

```bash
cd ~/wuprojects/uav01
OUT="06_resources/results/research1/E1_fifo/105fps_k4_window_$(date +%Y%m%d_%H%M%S)"
python -m uav01_experiments.research1.runners.ros_experiment run \
  --config 01_collaboration/configs/e1_fifo_window.yaml --output "$OUT"
python -m uav01_experiments.research1.runners.ros_experiment summarize --output "$OUT"
```

固定窗口 FIFO 只有同时满足下列条件才可进入正式对照：

| 文件/字段 | 要求 |
| --- | --- |
| `config.json` | `continue_on_scheduler_overflow=true`，且视频、模型、负载和公共参数与对照一致。 |
| `replay_state.json` | `status=complete`，观察窗口起止存在，时长符合预设。 |
| `run_status.json` | `state=completed`、`drain_timed_out=false`，且无 cleanup error。 |
| `validation.json` | `valid=true`。overflow 是已记录的调度结果，本身不会使日志结构校验失败。 |
| `summary.json` | `status=valid_logs`、`window_source=replay_window`、`comparison_eligible=true`。 |
| `scheduler_state.json` | `shutdown_complete=true`、`remaining_task_count=0`；记录真实 `queue_overflow_count`/`scheduler_drop_count`。 |

`last_frame_decided=false` 可能只是末帧被 reject-new，不等同于运行失败；仍需结合上述完整窗口、校验和排空条件。被拒绝输入保留在 `inputs.csv`/`frames.csv` 中并进入活动输入分母，不得删除后重算。历史归档确有使用此参数并通过上述状态的固定窗口运行，但这只是实现可行性的证据，不代表当前版本已复跑。

### 5.4 E2：Latest-only 固定窗口实验

除策略外保持相同条件：

```bash
OUT="06_resources/results/research1/E2_latest_only/105fps_$(date +%Y%m%d_%H%M%S)"
python -m uav01_experiments.research1.runners.ros_experiment run \
  --config 01_collaboration/configs/e2_latest_only.yaml --output "$OUT"
python -m uav01_experiments.research1.runners.ros_experiment summarize --output "$OUT"
```

Latest-only 的有效等待容量固定为 1；CLI 中其他容量值不会扩大其等待槽。检查 `scheduler_superseded_count`、被替换帧 ID、完成数和排空状态，而不是把替换误报为推理失败。它也必须满足 E1-B 表中的完整窗口、`completed`、`valid`、`comparison_eligible` 和正常排空条件（`continue_on_scheduler_overflow` 不适用）。

E1-B 与 E2 只有在输入视频及哈希、模型权重及哈希、输入尺寸、置信度、设备、FPS、活动窗口、五个 ROS pub/sub queue、资源采样间隔、运行环境和重复规则一致时才是成对对照；输出目录必须独立。报告应并列给出 FIFO 的拒绝数、Latest-only 的替换数，以及各自完成数、窗口内完成比例和排空情况。如果任一运行为 `failed`、`validation.valid=false` 或 `comparison_eligible=false`，该运行不得进入正式固定窗口聚合，但必须保留并作为失败/不完整运行报告。

## 6. 离散事件仿真实验运行

### 6.1 当前入口与输入构建

当前入口为 [`run_simulation.py`](../../05_experiments/research1/experiments/E3_deadline/D1_2_1_audit/run_simulation.py)。它会从冻结历史数据构建六条轨迹（105/120 FPS × 3），读取校准服务，并写入项目内 [`06_resources/results/`](../../06_resources/results/)。

先做单场景 Smoke Test：

```bash
cd ~/wuprojects/uav01
OUT="06_resources/results/research1/E3_deadline/smoke_$(date +%Y%m%d_%H%M%S)"
python -m uav01_experiments.research1.experiments.E3_deadline.D1_2_1_audit.run_simulation \
  --output "$OUT" --build-inputs \
  --load-fps 105 --replicate 1 --deadline-ms 50 --max-scenarios 1
```

注意：`--max-scenarios 1` 只验证输入、仿真和日志链路，不形成完整策略对照；由于策略循环顺序，它通常只运行首个符合条件的场景，不能据此声称 Deadline-aware 已比较。

### 6.2 完整矩阵

在预估磁盘和时间后，使用新的空目录：

```bash
OUT="06_resources/results/research1/E3_deadline/full_$(date +%Y%m%d_%H%M%S)"
python -m uav01_experiments.research1.experiments.E3_deadline.D1_2_1_audit.run_simulation \
  --output "$OUT" --build-inputs --progress-every 100
```

默认矩阵包括：

- 负载 `105, 120` FPS，三轮轨迹；
- FIFO K=1/4/16/512、Latest-only、Deadline-aware FIFO K=4；
- Deadline-aware 的 `50, 75, 100, 150, 250, 500, 1000 ms`；
- 主 `e2e` Deadline，并含 K=1 与 Scheduler-basis 消融；
- Rolling P90 N=50 主估计器及 Fixed Mean 控制；
- H=0、固定 H（105: 25.459 ms；120: 25.685 ms）；
- 实际服务倍率 1.0/1.1/1.2，其中 1.1/1.2 是假设压力敏感性，不是实测条件。

当前 [`analyze_results.py`](../../05_experiments/research1/experiments/E3_deadline/analysis/analyze_results.py) 的输入固定指向冻结的历史 D1.2 结果，并非任意 `--output` 的通用分析器。新自定义输出应先直接审查 `simulation_metrics.csv` 与任务/事件日志；若要复用历史分析脚本，需另行实现参数化，本轮未修改代码。

## 7. 实验输出和日志说明

### 在线 E1/E2

除 E0 的分阶段文件外，重点增加：

| 文件 | 用途 |
| --- | --- |
| `scheduler_events.csv` | 到达、入/出队、推理、发布、完成、overflow、替换和错误事件。 |
| `scheduler_state.json` | 队列/Worker 汇总、最大深度、处理/丢弃/替换计数和排空状态。 |
| `frames.csv` | 将输入、感知、决策和调度事件按 `frame_id` 关联。 |
| `summary.json` | 活动窗口吞吐、AoI、Queue Wait、P95、完整性和任务计数。 |

### E3

| 文件 | 用途 |
| --- | --- |
| `inputs/trace_manifest.json` | 轨迹来源、哈希、完整性、105/120 服务类型。 |
| `inputs/sim_input_*` | 每轮任务的源/调度到达和实际服务。 |
| `simulation_metrics.csv` | 每场景指标。 |
| `simulation_tasks.csv.gz` | 每任务时间、终态、预测和 Deadline。 |
| `simulation_events.csv.gz` | 每事件虚拟时间和队列状态。 |
| `simulation_run_manifest.json` | 策略、参数、场景数与文件哈希。 |

输出目录默认不可非空；`--overwrite` 会允许覆盖同名产物，正式实验优先使用新目录以保护可追溯性。

## 8. 指标统计及对照分析

### 在线口径

- 信息年龄（AoI）使用输入注入单调时刻和决策结果/发布时刻，在固定 replay 活动窗口积分；迟到旧帧不回退最新源时间。
- `effective_decision_fps = decision_count_in_window / observation_duration_sec`。
- 排队等待时间（Queue Wait）的 `scheduler_queue_wait_p95_ms` 来自已入队且出队任务的单调事件差。
- 窗口内完成比例可由 `decision_count_in_window / active_input_count` 计算；同时报告其现有补集字段 `active_input_without_in_window_decision_ratio`。

### 离线口径

- `aoi_active_*` 在 `[0, active_end_ms]` 虚拟时间窗口计算；`aoi_drain_*` 单列排空阶段。
- `queue_wait_ms = service_start_time_ms - scheduler_arrival_time_ms`；汇总有 mean/P50/P95/max。
- `total_completed_throughput_fps = active_completed_count / active_window_seconds`；按时吞吐用 `active_on_time_completed_count`。
- `final_completion_ratio = (completed_on_time + completed_late) / scheduler_arrival_count`。
- 完成任务的截止期违约率（Deadline Miss Rate）为 `deadline_miss_rate_completed = completed_late / completed`；所有到达任务中的迟到完成比例为 `late_completion_fraction_of_arrivals = completed_late / arrivals`。拒绝、过期、队满和 superseded 用各自 rate 与 `total_discard_rate` 报告。

### 解读原则

- 完成任务多，不代表信息一定新鲜：大 FIFO 可能有高最终完成量但 AoI 很高。
- 信息新鲜，不代表完成比例高：Latest-only 通过替换旧等待任务保持新鲜度。
- 平均时延低，不代表尾部好：必须检查 P95/peak 和重复间波动。
- Deadline miss 率低也可能源于大量准入拒绝；必须和按时吞吐、完成比例、discard 分类一起看。

## 9. 历史结果与当前版本复现

冻结历史索引见 [`06_resources/results_old/README.md`](../../06_resources/results_old/README.md)，阶段总结见[研究一实验阶段总结](../../06_resources/results_old/research1/summary/研究一实验阶段总结.md)。引用历史数值时必须写明“历史归档结果”，并保留运行条件、重复数和来源链接。

当前可确认的是：正式源码、历史轨迹和历史报告均存在；本轮没有重跑真实 YOLO、E0--E2 ROS 或 E3 完整矩阵。单元测试、CLI `--help` 或单场景 Smoke Test 都不能改写为“当前版本完整复现”。

## 10. 实验注意事项及常见问题

| 问题 | 处理 |
| --- | --- |
| ROS 入口不可用 | 在目标 WSL/终端检查 `/opt/ros/noetic/setup.bash`；本次 Codex shell 缺失，不能据此判断其他环境。 |
| FIFO 过载提前停止 | 未加继续参数时是保护实验，不能进入固定窗口对照；固定窗口必须加参数并逐项通过 E1-B 资格检查。 |
| Latest-only 看似“丢帧” | 检查 `latest_replace_old`/`superseded`，这是策略设计，不等于处理错误。 |
| E3 找不到输入 | 核对 `06_resources/` 下归档 ZIP 与 E1-A.2 `formal/` 是否存在及哈希。 |
| E3 目录非空 | 使用新输出目录；不要轻易用 `--overwrite` 覆盖正式证据。 |
| 把 120 FPS 写成实测完整轨迹 | 修正为“实测到达 + 已完成服务样本的确定性 bootstrap 合成逐任务服务”。 |
| 策略任务数不守恒 | 检查 completed、admission/queue-full reject、expired、superseded、error、pending 的互斥终态和 `conservation_unaccounted_count`。 |
| 比较不公平 | 对照每轮 `config.json`、轨迹哈希、窗口、资源状态和非研究变量。 |

