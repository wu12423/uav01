# 辅助脚本

本目录保存环境检查工具、底层加速库检查程序及独立的 ROS 示例；它们不等同于正式 Baseline 实现。Baseline 代码见 [00_baseline/](../00_baseline/)，当前状态见 [Baseline 概述](../08_docs/02_baseline/baseline_overview.md)。

| 文件 | 用途 |
|---|---|
| [wsl_env_check.sh](wsl_env_check.sh) | 检查 WSL2 开发端系统、Python、ROS、DNN 依赖及项目文件，并在本目录生成带时间戳的 Markdown 报告 |
| [uav_hw_check.sh](uav_hw_check.sh) | 检查 Jetson/机载端系统、软件与外设接口，并在本目录生成带时间戳的 Markdown 报告 |
| [cuda_test.cu](cuda_test.cu)、[cudnn_test.c](cudnn_test.c) | CUDA 与 cuDNN 检查源码；同名无扩展名文件是已有可执行程序 |
| [baseline_smoke.py](baseline_smoke.py) | 独立的 ROS 图像—检测—规则决策示例；其消息格式和动作名称与 [00_baseline/](../00_baseline/) 不同，不作为正式 Baseline 入口 |

[已有 WSL 报告（2026-10-26）](wsl_env_report_20261026_161457.md)和[已有 WSL 报告（2026-11-10）](wsl_env_report_20261110_193841.md)是各自生成时的环境快照，不代表当前状态。脚本本身也只检查其代码列出的项目；找到包或文件不等于模型推理、ROS 通信或硬件功能已通过。
