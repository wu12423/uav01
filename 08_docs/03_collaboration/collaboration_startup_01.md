# 协同调度实验运行说明

## 1. 说明

本文记录研究一协同调度实验（E1--E3）的运行步骤。E1/E2 在 E0 同步 Baseline 的同一 ROS1 感知与规则决策链上运行；E3 则复用冻结历史轨迹，在虚拟时间中进行离线离散事件仿真。

| 实验 | 感知模式 | 目的 |
| --- | --- | --- |
| E1-A | `fifo_worker` | 验证 FIFO 等待队列满时拒绝新任务并触发保护性停止。 |
| E1-B | `fifo_worker` | 在固定观测窗口内记录 FIFO 的完成、排队和拒绝结果。 |
| E2 | `latest_only` | 保留最新等待任务，比较信息新鲜度和完成率的权衡。 |
| E3 | Deadline-aware FIFO 等 | 以历史轨迹比较 FIFO、Latest-only 与 Deadline-aware FIFO 的截止期、时延和 AoI 权衡。 |

E0 同步 Baseline 的环境和链路检查见 [Baseline 运行说明](../02_baseline/baseline_startup_01.md)。E3 的实验设计、指标定义和专项分析见[研究一专项实验手册](collaboration_experiment.md)。

## 2. 调度策略与比较原则

- `fifo_worker`：单个 Worker 按到达顺序处理任务。等待队列达到 `scheduler_capacity` 后，新任务为 `queue_overflow`，不会覆盖已有任务。
- `latest_only`：最多保留一个等待任务。新到达任务会替换旧等待任务，旧任务状态为 `superseded`，这不是推理失败。
- 两种方式均不取消正在推理的任务，均在 replay 结束后排空已接受任务。

正式对照时，除 `perception_mode` 和 FIFO 容量外，视频及哈希、模型及哈希、图像尺寸、置信度、设备、目标类别、阈值、输入 FPS、活动时长、ROS 队列和资源采样间隔必须保持一致。

## 3. 环境准备

环境搭建见 [环境配置说明](../01_environment/environment_setup_02.md)。在项目目录中激活运行环境并安装本地包：

```bash
conda activate dnn01
cd ~/wuprojects/uav01
python -m pip install -e 00_baseline -e 01_collaboration -e 05_experiments
```

程序根据源文件位置确定项目资源路径。新结果必须写入 [`06_resources/results/`](../../06_resources/results/)；[`06_resources/results_old/`](../../06_resources/results_old/) 是只读历史证据，不可作为新输出位置。

检查 Python 依赖和调度模块：

```bash
python -c 'import cv2, torch, ultralytics, uav01_baseline, uav01_collaboration, uav01_experiments; print("Python environment OK")'
python -m pip check
python -m unittest discover -s 01_collaboration/tests -t . -v
```

在线 E1/E2 另需 ROS1 Noetic、已构建的 `uav01_ros` 与可用的 ROS Master。终端 (1) 中启动并保持：

```bash
roscore
```

终端 (2) 中重新激活 `dnn01` 并进入项目目录后，检查：

```bash
python -c 'import cv2, torch, ultralytics, rospy, rosgraph, uav01_ros, uav01_experiments; from cv_bridge import CvBridge; print("E1/E2 environment OK")'
python -c 'import rosgraph; assert rosgraph.is_master_online(), "ROS master unavailable"; print("ROS master OK")'
```

## 4. E1-A：FIFO 溢出保护验证

该实验只验证“队满时拒绝新任务并安全停止”，预期运行状态为失败或不完整，**不能**与 E2 做吞吐、AoI 或完成率对照。

以下命令使用 105 FPS 制造过载；不要加入 `--continue-on-scheduler-overflow`：

```bash
OUT="06_resources/results/research1/E1_fifo/overflow_$(date +%Y%m%d_%H%M%S)"
python -m uav01_experiments.research1.runners.ros_experiment run \
  --config 01_collaboration/configs/e1_fifo_overflow.yaml --output "$OUT"
python -m uav01_experiments.research1.runners.ros_experiment summarize --output "$OUT"
```

检查 `perception_error.json.status=queue_overflow`、`scheduler_state.json.queue_overflow_count >= 1` 与 `run_status.json.state=failed`。保留这份失败记录，但不要删除其缺失或失败行后报告完成率。

## 5. E1-B：FIFO 固定窗口对照

固定窗口对照需显式加入 `--continue-on-scheduler-overflow`。队满的新任务仍被拒绝并记录，但 replay 会完成预设窗口，已接受任务随后排空。

```bash
OUT="06_resources/results/research1/E1_fifo/105fps_k4_window_$(date +%Y%m%d_%H%M%S)"
python -m uav01_experiments.research1.runners.ros_experiment run \
  --config 01_collaboration/configs/e1_fifo_window.yaml --output "$OUT"
python -m uav01_experiments.research1.runners.ros_experiment summarize --output "$OUT"
```

只有同时满足下列条件，才可作为固定窗口的正式对照：

| 文件 | 要求 |
| --- | --- |
| `run_status.json` | `state=completed`、`drain_timed_out=false`，无 cleanup error。 |
| `replay_state.json` | `status=complete`，观察窗口完整。 |
| `validation.json` | `valid=true`。 |
| `summary.json` | `status=valid_logs`、`window_source=replay_window`、`comparison_eligible=true`。 |
| `scheduler_state.json` | `shutdown_complete=true`、`remaining_task_count=0`。 |

`last_frame_decided=false` 可能仅表示最后一帧被 FIFO 拒绝；应结合完整窗口、日志校验和排空状态判断，而不是单独判定失败。

## 6. E2：Latest-only 固定窗口对照

E2 的非研究条件必须与 E1-B 相同；改变点仅为 `latest_only`。其有效等待容量固定为 1，`--scheduler-capacity` 不会扩大该等待槽。

```bash
OUT="06_resources/results/research1/E2_latest_only/105fps_$(date +%Y%m%d_%H%M%S)"
python -m uav01_experiments.research1.runners.ros_experiment run \
  --config 01_collaboration/configs/e2_latest_only.yaml --output "$OUT"
python -m uav01_experiments.research1.runners.ros_experiment summarize --output "$OUT"
```

除第 5 节的完整性条件外，还应检查 `scheduler_superseded_count`、被替换的帧 ID、完成数和排空状态。`superseded` 是策略的正常终态，不应归为模型或 ROS 错误。

## 7. 输出文件与指标

在线 E1/E2 都会生成 E0 的输入、感知、决策和资源日志，并额外生成：

| 文件 | 主要内容 |
| --- | --- |
| `scheduler_events.csv` | 到达、入/出队、完成、overflow、替换与错误事件。 |
| `scheduler_state.json` | Worker 状态、容量、队列深度、完成/拒绝/替换与排空统计。 |
| `frames.csv` | 按 `frame_id` 关联输入、感知、决策与调度事件。 |
| `summary.json` | 吞吐、完成比例、AoI、Queue Wait、P95、完整性和对照资格。 |
| `validation.json` / `report.md` | 日志结构校验与可读汇总报告。 |

报告 E1/E2 时至少并列比较：活动窗口输入数、窗口内决策数和完成比例、`scheduler_queue_wait_p95_ms`、端到端延迟 P95、AoI P95、FIFO 拒绝数、Latest-only 替换数及排空状态。完成数高不代表信息更新；AoI 较低也可能以替换旧任务为代价。

## 8. E3：Deadline-aware 离线离散事件仿真

E3 不启动 `roscore`、ROS 节点、YOLO 或视频回放；它读取冻结历史数据构造任务轨迹，并由单 Worker 离散事件模拟器比较策略。因此仅需完成第 3 节的 Python 环境准备，不需要 E1/E2 的 ROS 环境检查。

当前入口为 [`run_simulation.py`](../../05_experiments/research1/experiments/E3_deadline/D1_2_1_audit/run_simulation.py)。`--build-inputs` 会将所用的轨迹和服务校准副本写入本次输出目录，输入源仍来自只读的 [`06_resources/results_old/`](../../06_resources/results_old/)。105 FPS 使用历史实测完整服务轨迹；120 FPS 的到达轨迹来自历史运行，但逐任务服务时间是从实测完成样本确定性 bootstrap 的合成值。

### 8.1 最小链路验证

先运行单场景 Smoke Test，确认历史输入、仿真器和日志写出均可用：

```bash
OUT="06_resources/results/research1/E3_deadline/smoke_$(date +%Y%m%d_%H%M%S)"
python -m uav01_experiments.research1.experiments.E3_deadline.D1_2_1_audit.run_simulation \
  --output "$OUT" --build-inputs \
  --load-fps 105 --replicate 1 --deadline-ms 50 --max-scenarios 1
```

检查 `$OUT/run_manifest.json`、`simulation_metrics.csv`、`simulation_tasks.csv.gz` 和 `simulation_events.csv.gz` 是否生成。`--max-scenarios 1` 仅验证链路，通常只执行首个符合条件的策略场景，不能用于策略比较或 Deadline-aware 结论。

### 8.2 完整矩阵

使用新的空目录运行完整 E3 矩阵：

```bash
OUT="06_resources/results/research1/E3_deadline/full_$(date +%Y%m%d_%H%M%S)"
python -m uav01_experiments.research1.experiments.E3_deadline.D1_2_1_audit.run_simulation \
  --output "$OUT" --build-inputs --progress-every 100
```

默认矩阵包含：105/120 FPS、每种负载三条轨迹；FIFO K=1/4/16/512、Latest-only、Deadline-aware FIFO K=4；Deadline-aware 的 50--1000 ms 截止期；端到端截止期及少量 Scheduler-basis/K=1 消融；Rolling P90 N=50 主估计器、Fixed Mean 对照、H=0/固定交接时延，以及 1.0/1.1/1.2 服务倍率。后两种倍率是压力敏感性假设，不是额外实测条件。

新运行应直接查看 `simulation_metrics.csv` 与任务/事件日志。当前 [`analyze_results.py`](../../05_experiments/research1/experiments/E3_deadline/analysis/analyze_results.py) 固定读取历史 D1.2 结果，不是任意新输出目录的通用分析器。

## 9. 复现要求与常见问题

1. 每次运行使用独立时间戳目录，保留成功、失败与短测记录。
2. 正式比较至少重复运行，并记录主机、Python、ROS、依赖版本和资源状态。
3. 不同 FPS、视频/模型哈希、ROS 队列或活动时长的数据不得直接合并。
4. E1-A 是保护机制验证；只有 E1-B 与 E2 在共同条件和完整窗口均通过后才能配对比较。
5. E3 的新输出必须使用独立目录；不得覆盖 `results_old` 中的冻结历史证据。Smoke Test 不等同于完整 E3 矩阵复现。

| 现象 | 检查 |
| --- | --- |
| `ROS master unavailable` | 在另一个已加载 Noetic 的终端启动并保持 `roscore`。 |
| FIFO 运行过早停止 | 检查是否为 E1-A；若要固定窗口对照，加入 `--continue-on-scheduler-overflow`。 |
| Latest-only 看似丢帧 | 查看 `scheduler_events.csv` 中的 `latest_replace_old` 与汇总的 superseded 计数。 |
| 输出路径被拒绝 | `--output` 必须在 `06_resources/results/` 下且为新目录。 |
| 指标无法比较 | 逐项核对各运行的 `config.json`、输入/模型哈希、窗口与资源状态。 |
| E3 找不到输入 | 检查 [`06_resources/results_old/`](../../06_resources/results_old/) 中的 E1 与 E3 归档数据是否完整。 |
| E3 输出目录非空 | 改用新的时间戳目录；除非明确需要覆盖测试结果，不使用 `--overwrite`。 |
