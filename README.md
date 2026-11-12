# UAV Runtime

无人系统感知、决策模块的协同运行与部署研究工程。当前计划以 YOLO26n 和规则策略建立 Baseline，再研究任务调度、自适应配置及跨平台验证。总体目标与阶段安排见 [项目概览](08_docs/00_planning/project_overview.md)。

## 目录

| 目录 | 用途与当前状态 |
|---|---|
| [00_baseline/](00_baseline/) | 纯 Python 感知—规则决策示例代码；配置指向的模型与输入尚未放入资源目录 |
| [01_collaboration/](01_collaboration/) | 协同交互与任务调度实现区，目前为占位目录 |
| [02_adaptive/](02_adaptive/) | 资源与任务状态感知、自适应配置实现区，目前为占位目录 |
| [03_deployment/](03_deployment/) | 跨平台部署与适配实现区，目前为占位目录 |
| [04_ros1_ws/](04_ros1_ws/) | ROS1 catkin 工作空间；有构建元数据，`src/` 尚无功能包 |
| [05_experiments/](05_experiments/) | 实验程序与结果区，目前为占位目录 |
| [06_resources/](06_resources/) | 模型、样例、数据和结果区，目前为占位目录 |
| [07_scripts/](07_scripts/) | 环境检查、CUDA/cuDNN 检查及独立示例；见[脚本说明](07_scripts/README.md) |
| [08_docs/](08_docs/) | 规划、环境、Baseline 和研究文档；见[文档索引](08_docs/README.md) |
| [09_others/](09_others/) | 安装包等暂未归类资料 |
| [10_thirdparty/](10_thirdparty/) | 第三方源码与资源；来源和版本见[第三方资料](10_thirdparty/README.md) |

目前的 [Baseline 概述](08_docs/02_baseline/baseline_overview.md)是实施规划，[当前代码讲解](08_docs/02_baseline/baseline_explain.md)解释 [00_baseline/](00_baseline/) 的实际代码。正式 Baseline 尚未完成搭建和验收。

