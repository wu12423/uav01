# AGENTS.md

本文件说明本仓库的研究目标、代码职责和验证方式，适用于在仓库中工作的编码助手。每轮任务的具体范围以用户的指令为准。

## 研究目标

本项目研究智能无人系统中算法模块的协同运行、部署效能与跨平台验证。当前基线使用 YOLO、规则决策和固定视频回放；E1/E2 在同一 ROS1 感知链路中比较调度策略，E3 用冻结历史轨迹进行离散事件仿真。首版任务使用目标方位判定，以观察源数据变旧、输出更新变慢或推理配置变化对决策结果的影响。

| 研究内容 | 主要问题 | 实验约定 |
| --- | --- | --- |
| 研究一｜算法协同与数据链路优化 | 感知与决策之间存在频率差异、排队和处理开销，导致决策使用的数据变旧。 | 固定模型、推理后端、输入尺寸和决策逻辑，控制输入负载，比较 FIFO、Latest-only 和 Deadline-aware 策略。记录端到端时延、决策侧 AoI、输出频率和未产出决策的输入比例。 |
| 研究二｜算法部署效能与自适应优化 | 场景或资源负载变化时，固定运行配置难以兼顾任务效果、实时性和资源开销。 | 固定链路策略与决策逻辑，先在不同负载或场景下分别测量固定配置，再与自适应策略比较。候选配置以预实验为准。 |
| 研究三｜跨平台部署与验证 | 模块接口、推理后端和平台依赖影响迁移与复用。 | 通过感知、决策及平台接口复用实验链路，记录各平台实际验证的环节。WSL2 用于前期开发，Jetson Orin NX 是当前主要部署验证平台。 |

## 代码职责

- `00_baseline/` 是 E0 正式基线，包含检测器、数据结构、选框、状态构建、规则决策、配置和单元测试。
- `01_collaboration/` 包含 E1/E2 调度和 E3 离散事件仿真模型。新增策略应保留可独立运行的固定配置，供后续对照。
- `04_ros1_ws/src/uav01_ros/` 是 ROS1 运行时适配包。修改其依赖时，同时更新 `package.xml` 与 `CMakeLists.txt`。
- `05_experiments/` 负责实验编排、运行监管、日志校验、指标与分析。新代码优先从 `uav01_experiments.common` 或 `uav01_experiments.research1` 导入，不在顶层兼容入口中增加实现。
- `02_adaptive/`、`03_deployment/`、`05_experiments/research2/` 和 `05_experiments/research3/` 为后续阶段预留。没有明确任务时，不在其中实现或假定实验方案。
- 外部仓库仅用于借鉴；引入外部代码时记录来源与许可证。`10_thirdparty/` 保存本机第三方源码、模型和推理引擎，不是活动项目代码入口。

## 开发与运行环境

- 本地包从项目根目录以 editable 方式安装：`00_baseline`、`01_collaboration`、`05_experiments`。
- `00_baseline[inference]` 提供 Ultralytics 推理依赖；`05_experiments[online]` 提供 OpenCV 与 PyYAML；`05_experiments[analysis]` 提供 Matplotlib。E3 仿真不需要 YOLO、OpenCV 或 Matplotlib。
- ROS1 在线 E0--E2 实验需要 ROS Noetic、`rospy` 和 `cv_bridge`；它们由系统 ROS 提供，不能由 pip extras 替代。运行前在现场环境确认 `/opt/ros/noetic/setup.bash`、Python 解释器和 ROS Python 包能够共同工作。
- 在线运行前，在一个已加载 ROS 环境的终端启动 `roscore`，再在另一个加载相同 ROS 环境的终端执行活动入口：`python -m uav01_experiments.research1.runners.ros_experiment run ...`。Pure Python 入口为 `python -m uav01_experiments.research1.runners.pure_python ...`。参数示例见 `08_docs/02_baseline/baseline_startup_01.md` 与 `08_docs/03_collaboration/collaboration_startup_01.md`。
- 准备 Jetson 部署时，先验证单图检测及后处理，再接回同一条 ROS 链路。使用 TensorRT 时，在目标环境验证或构建匹配的 engine，记录运行时、精度和模型版本。

## 启动实验

从项目根目录安装本地包。E0--E2 的视频推理需要 `inference` 与 `online` extras；E3 不需要这些视觉依赖：

```bash
conda activate dnn01
cd ~/wuprojects/uav01
python -m pip install -e 00_baseline -e 01_collaboration -e 05_experiments
python -m pip install -e "00_baseline[inference]" -e "05_experiments[online]"
```

E0 Pure Python 可直接运行：

```bash
python -m uav01_experiments.research1.runners.pure_python \
  --config 00_baseline/configs/baseline.yaml \
  --output "06_resources/results/research1/E0_baseline/pure_$(date +%Y%m%d_%H%M%S)"
```

E0、E1 与 E2 的 ROS 运行先在终端一启动 ROS Master：

```bash
source /opt/ros/noetic/setup.bash
conda activate dnn01
roscore
```

终端二加载相同 ROS 与 Python 环境，确认依赖和 Master 后运行配置；每次使用新的输出目录：

```bash
source /opt/ros/noetic/setup.bash
conda activate dnn01
cd ~/wuprojects/uav01
python -c 'import cv2, torch, ultralytics, rospy, rosgraph, uav01_ros, uav01_experiments; from cv_bridge import CvBridge; print("ROS environment OK")'
python -c 'import rosgraph; assert rosgraph.is_master_online(), "ROS master unavailable"; print("ROS master OK")'

OUT="06_resources/results/research1/E0_baseline/legacy_sync_$(date +%Y%m%d_%H%M%S)"
python -m uav01_experiments.research1.runners.ros_experiment run \
  --config 00_baseline/configs/e0_ros.yaml --output "$OUT"
python -m uav01_experiments.research1.runners.ros_experiment summarize --output "$OUT"
```

E1 与 E2 使用相同运行器，分别传入 `01_collaboration/configs/e1_fifo_window.yaml` 或 `01_collaboration/configs/e2_latest_only.yaml`，并将输出置于相应的 `E1_fifo/` 或 `E2_latest_only/` 新目录。E1-A 溢出保护实验使用 `e1_fifo_overflow.yaml`；它是保护机制验证，不能作为与 E2 的正式对照。

E3 不启动 ROS、YOLO 或视频回放。先按 `06_resources/results_old/E3_RESTORE.md` 校验冻结输入，再运行单场景 Smoke Test：

```bash
cd ~/wuprojects/uav01/06_resources/results_old
sha256sum -c E3_HISTORY_MANIFEST.sha256

cd ~/wuprojects/uav01
OUT="06_resources/results/research1/E3_deadline/smoke_$(date +%Y%m%d_%H%M%S)"
python -m uav01_experiments.research1.experiments.E3_deadline.D1_2_1_audit.run_simulation \
  --output "$OUT" --build-inputs --load-fps 105 --replicate 1 --deadline-ms 50 --max-scenarios 1
```

Smoke Test 只验证 E3 输入、仿真和日志链路，不能用于策略比较或完整复现结论。

## 数据与测量

- 每轮保存实际配置、输入标识和原始日志。跨阶段用同一个源帧编号关联，能追溯每条决策所用的图像。回放时分别保留注入时间和原始采集或视频时间，跨节点时间差采用一致的时钟口径。
- 至少记录实际发布的输入、感知接收、推理调用起止、感知结果发布和决策输出时间。按实际计时边界命名指标；显式测量入队与出队后，单独报告队列等待时间。
- 区分目标居中、该帧未检测到目标，以及输入帧没有对应决策输出。保存发布侧记录，便于统计无输出帧、输出间隔和实际吞吐。
- 单次输出的数据年龄是输出时刻减去其源帧时刻。统计整段运行的 AoI 时，按决策端已获得的最新有效更新计算，并覆盖两个更新之间的时段。
- 对照实验优先复用同一输入和同一套日志口径。记录实际输入与输出频率、端到端时延分位数及任务效果。Jetson 部署测试按实验需要记录 CPU、GPU、内存和温度，优先复用 `tegrastats` 等现有采集工具。
- 新实验输出只能写入 `06_resources/results/` 下的新目录；不要覆盖已有正式输出。`06_resources/results_old/` 是只读冻结历史证据，禁止改写、移动或作为新输出目录。
- E3 所需历史数据按 `06_resources/results_old/E3_RESTORE.md` 恢复和校验。105 FPS 使用完整历史实测服务轨迹；120 FPS 是基于历史完成样本的确定性 bootstrap 合成服务轨迹，不应表述为完整实测轨迹。

## 修改后的验证

1. 修改基线算法、调度器或 ROS 适配时，运行受影响的单元测试；若变更涉及多个入口，抽查共同处理的源帧，核对选中目标、规则输出、调度终态和无目标行为。
2. 调整链路或测量代码时，检查源帧关联、日志计数、终态守恒和时间边界。固定输入下的 E1/E2 对照只改变研究变量，并记录实际负载和观测结果。
3. 涉及 E3 历史输入时，先在 `06_resources/results_old/` 执行 `sha256sum -c E3_HISTORY_MANIFEST.sha256`，再用新的 `06_resources/results/` 输出目录运行单场景 Smoke Test。Smoke Test、单元测试或历史归档结果都不能表述为当前完整复现。
4. 汇报改动文件、实际运行命令、验证结果和日志位置。注明验证平台与环节，区分单图推理、ROS 通信、完整实验链路和实机闭环。
5. 修改运行入口、输出位置、模型来源、实验条件或目录职责时，同步更新根目录 `README.md`、`08_docs/README.md` 和相应阶段的运行说明。交付压缩包遵循 `08_docs/07_others/code_packaging.md`；打包前检查 `git status --ignored`。
