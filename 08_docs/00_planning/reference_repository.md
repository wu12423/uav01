# 工程参考仓库、项目汇总

最近更新 2026.10.28

## 1. 基础 Baseline 工程

当前工程主要目标需求：

- Ubuntu 20.04 LTS
- ROS1 Noetic
- Python 3.8 (基础环境/ROS1)
- Yolo 11/26 (感知模块)
- 强化学习 PPO/DDPG (决策模块)
- Jetson Orin NX

| 仓库/项目 | 仓库信息 | 关键技术栈 | 概述 | 备注 |
|:---:|:---:|:---:|:---:|:---:|
| [(占位)**bing**](https://cn.bing.com) | 占位 | • 清洗<br>• 标注<br>• 增强 | 1 | 1 |
| [**jetson-inference**](https://github.com/dusty-nv/jetson-inference) | • Stars: 9023<br>• Forks: 3114<br>• License: MIT | • TensorRT<br>• C++/Python | 1 | 1 |
| [**darknet_ros**](https://github.com/leggedrobotics/darknet_ros) | • Stars: 2439<br>• Forks: 1198<br>• License: BSD-3-Clause | • Ubuntu: 20.04<br>• ROS: 1 Noetic<br>• C++ | 1 | 1 |
| [**ros_deep_learning**](https://github.com/dusty-nv/ros_deep_learning) | • Stars: 984<br>• Forks: 263<br>• License: 未声明 | • ROS: 1/2<br>• TensorRT<br>• C++ | 1 | 1 |
| [**TensorRT-YOLO11**](https://github.com/emptysoal/TensorRT-YOLO11) | • Stars: 347<br>• Forks: 53<br>• License: MIT | • TensorRT: 8+<br>• Python/C++ | 1 | 1 |
| [**ultralytics_ros<br>(noetic-devel分支)**](https://github.com/Alpaca-zip/ultralytics_ros/tree/noetic-devel) | • Stars: 328<br>• Forks: 64<br>• License: AGPL-3.0 | • Ubuntu: 20.04<br>• ROS: 1 Noetic<br>• Python: 3.8<br>• C++ | 1 | 1 |
| [**yolov5_ros**](https://github.com/mats-robotics/yolov5_ros) | • Stars: 259<br>• Forks: 69<br>• License: GPL-3.0 | • Ubuntu: 20.04<br>• ROS: 1 Noetic<br>• Python: 3.8 | 1 | 1 |
| [**yolov5-tensorrt**](https://github.com/noahmr/yolov5-tensorrt) | • Stars: 129<br>• Forks: 26<br>• License: MIT | • TensorRT<br>• C++/Python | 1 | 1 |
| [**YOLOs-CPP-TensorRT**](https://github.com/Geekgineer/YOLOs-CPP-TensorRT) | • Stars: 90<br>• Forks: 8<br>• License: AGPL-3.0 | • TensorRT<br>• C++ | 1 | 1 |
| [**YOLOv8-ROS-TensorRT**](https://github.com/linClubs/YOLOv8-ROS-TensorRT) | • Stars: 89<br>• Forks: 16<br>• License: MIT | • Ubuntu: 20.04<br>• ROS: 1 Noetic<br>• TensorRT<br>• C++ | 1 | 1 |
| [**Yolov8TensorrtRos**](https://github.com/NingMingHao/Yolov8TensorrtRos) | • Stars: 43<br>• Forks: 7<br>• License: 未声明 | • ROS: 1<br>• TensorRT<br>• C++ | 1 | 1 |
| [**robosense_ac_perception**](https://github.com/RoboSense-Robotics/robosense_ac_perception) | • Stars: 19<br>• Forks: 2<br>• License: Apache-2.0 | • ROS: 1 Noetic/2<br>• TensorRT/RKNN<br>• C++ | 1 | 1 |
| [**sb3_ros_support**](https://github.com/ncbdrck/sb3_ros_support) | • Stars: 7<br>• Forks: 1<br>• License: MIT | • Ubuntu: 20.04<br>• ROS: 1 Noetic<br>• Python: 3.8 | 1 | 1 |
| [**yolov7_tensorrt_ros**](https://github.com/liyih/yolov7_tensorrt_ros) | • Stars: 6<br>• Forks: 0<br>• License: MIT | • ROS: 1<br>• TensorRT<br>• C++ | 1 | 1 |
| [**rocket_tracker<br>(TensorRT-NoSharedMemory分支)**](https://github.com/DavidBaldsiefen/rocket_tracker/tree/TensorRT-NoSharedMemory) | • Stars: 2<br>• Forks: 1<br>• License: MIT | • ROS: 1 Melodic<br>• TensorRT<br>• C++ | 1 | 1 |
| [**yolov11_tensorrt_ros**](https://github.com/HNU-CAT/yolov11_tensorrt_ros) | • Stars: 1<br>• Forks: 0<br>• License: 未声明 | • ROS: 1<br>• TensorRT<br>• C++ | 1 | 1 |
| [**yolo11_jetson_orin_nano**](https://github.com/smbunn/yolo11_jetson_orin_nano) | • Stars: 1<br>• Forks: 0<br>• License: 未声明 | • YOLO: 11<br>• Jetson Orin Nano<br>• Python | 1 | 1 |
| [**YOLO-InferenceFlow**](https://github.com/edramos-lab/YOLO-InferenceFlow) | • Stars: 0<br>• Forks: 0<br>• License: MIT | • YOLO: 11<br>• ONNX/TensorRT<br>• Python | 1 | 1 |
| [**yolo_trt_ros**](https://github.com/ntnu-arl/yolo_trt_ros) | • Stars: 0<br>• Forks: 0<br>• License: MIT | • Ubuntu: 18.04<br>• ROS: 1 Melodic<br>• TensorRT<br>• Python | 1 | 1 |
| [**jetson-yolo-trt**](https://github.com/Hung6779/jetson-yolo-trt) | 失效 | | 1 | 1 |


## 2. 研究一：算法协同运行与任务调度优化研究


| 仓库/项目 | 仓库信息 | 关键技术栈 | 概述 | 备注 |
|:---:|:---:|:---:|:---:|:---:|
| [**image_pipeline**](https://github.com/ros-perception/image_pipeline) | • Stars: 970<br>• Forks: 789<br>• License: NOASSERTION | • ROS: 1 Noetic/2<br>• C++/Python | 1 | 1 |
| [**topic_tools<br>(ros_comm 内 ROS1 包)**](https://github.com/ros/ros_comm/tree/noetic-devel/tools/topic_tools) | • Stars: 803<br>• Forks: 917<br>• License: 未声明 | • ROS: 1 Noetic<br>• C++ | 1 | 1 |
| [**message_filters<br>(ros_comm 内 ROS1 包)**](https://github.com/ros/ros_comm/tree/noetic-devel/utilities/message_filters) | • Stars: 803<br>• Forks: 917<br>• License: 未声明 | • ROS: 1 Noetic<br>• C++ | 1 | 1 |
| [**vision_opencv**](https://github.com/ros-perception/vision_opencv) | • Stars: 673<br>• Forks: 655<br>• License: Apache-2.0 | • ROS: 1 Noetic/2<br>• C++/Python | 1 | 1 |
| [**vision_msgs**](https://github.com/ros-perception/vision_msgs) | • Stars: 186<br>• Forks: 86<br>• License: Apache-2.0 | • ROS: 1 Noetic/2 | 1 | 1 |
| [**image_common**](https://github.com/ros-perception/image_common) | • Stars: 153<br>• Forks: 255<br>• License: NOASSERTION | • ROS: 1 Noetic/2<br>• C++/Python | 1 | 1 |
| [**Reef**](https://github.com/SJTU-IPADS/reef) | • Stars: 108<br>• Forks: 11<br>• License: Apache-2.0 | • CUDA<br>• C++ | 1 | 1 |
| [**image_transport_plugins**](https://github.com/ros-perception/image_transport_plugins) | • Stars: 79<br>• Forks: 139<br>• License: BSD-3-Clause | • ROS: 1 Noetic/2<br>• C++ | 1 | 1 |
| [**Reducto**](https://github.com/reducto-sigcomm-2020/reducto) | • Stars: 48<br>• Forks: 20<br>• License: 未声明 | | 1 | 1 |
| [**imagezero_transport**](https://github.com/swri-robotics/imagezero_transport) | • Stars: 37<br>• Forks: 11<br>• License: BSD-3-Clause | • ROS: 1 Indigo/Jade/Kinetic/Lunar<br>• C++ | 1 | 1 |
| [**FilterForward**](https://github.com/viscloud/ff) | • Stars: 30<br>• Forks: 5<br>• License: Apache-2.0 | | 1 | 1 |
| [**ROS V2X Benchmarking Suite**](https://github.com/ika-rwth-aachen/ros-v2x-benchmarking-suite) | • Stars: 19<br>• Forks: 3<br>• License: MIT | | 1 | 1 |
| [**EdgeCam**](https://github.com/MSNLAB/EdgeCam) | • Stars: 18<br>• Forks: 4<br>• License: MIT | | 1 | 1 |
| [**PipelineScheduler**](https://github.com/tungngreen/PipelineScheduler) | • Stars: 13<br>• Forks: 2<br>• License: MIT | • Docker<br>• gRPC<br>• C++ | 1 | 1 |
| [**LatencyNodes**](https://github.com/worv-ai/LatencyNodes) | • Stars: 9<br>• Forks: 0<br>• License: Apache-2.0 | • ROS: 1<br>• Isaac Sim<br>• Python | 1 | 1 |
| [**ApproxDet（purdue-dcsl 仓库）**](https://github.com/purdue-dcsl/ApproxDet) | • Stars: 9<br>• Forks: 2<br>• License: 未声明 | • Faster R-CNN/R-FCN<br>• Python | 1 | 1 |
| [**RSEE**](https://github.com/fangvv/RSEE) | • Stars: 9<br>• Forks: 1<br>• License: Apache-2.0 | • Python | 1 | 1 |
| [**EVA**](https://github.com/git-disl/EVA) | • Stars: 8<br>• Forks: 3<br>• License: 未声明 | | 1 | 1 |
| [**How2Compress**](https://github.com/wyhallenwu/how2compress) | • Stars: 8<br>• Forks: 0<br>• License: 未声明 | | 1 | 1 |
| [**RosBenchmarks**](https://github.com/Hugal31/RosBenchmarks) | • Stars: 5<br>• Forks: 1<br>• License: 未声明 | • ROS: 1/2<br>• C++ | 1 | 1 |
| [**ROS TopicStatistics**](https://github.com/ros/ros_comm_msgs) | • Stars: 5<br>• Forks: 20<br>• License: 未声明 | • ROS: 1 Noetic | 1 | 1 |
| [**CROS-RT**](https://github.com/solnyun/CROS-RT) | • Stars: 4<br>• Forks: 0<br>• License: 未声明 | • ROS: 2<br>• C++ | 1 | 1 |
| [**RTInfer**](https://github.com/ELE-Jay/RTInfer) | • Stars: 4<br>• Forks: 0<br>• License: MIT | | 1 | 1 |
| [**ros1_evaluation**](https://github.com/m-yuya/ros1_evaluation) | • Stars: 4<br>• Forks: 4<br>• License: 未声明 | • ROS: 1/2<br>• C++ | 1 | 1 |
| [**ros-cam-latency**](https://github.com/plusk01/ros-cam-latency) | • Stars: 3<br>• Forks: 1<br>• License: 未声明 | • ROS: 1<br>• Python | 1 | 1 |
| [**PAES**](https://github.com/Kushalk0677/Priority-Aware-Adaptive-Scheduling-for-Multi-Model-Edge-AI-Systems) | • Stars: 3<br>• Forks: 0<br>• License: MIT | • Python | 1 | 1 |
| [**ros2_executor_evaluations**](https://github.com/tu-dortmund-ls12-rt/ros2_executor_evaluations) | • Stars: 1<br>• Forks: 0<br>• License: Apache-2.0 | • ROS: 2<br>• C++ | 1 | 1 |
| [**Anytime-Development**](https://github.com/HarunTeper/Anytime-Development) | • Stars: 1<br>• Forks: 1<br>• License: Apache-2.0 | • ROS: 2<br>• C++ | 1 | 1 |
| [**ros_camera_server_benchmark**](https://github.com/StefanFabian/ros_camera_server_benchmark) | • Stars: 1<br>• Forks: 0<br>• License: 未声明 | • ROS: 2<br>• C++ | 1 | 1 |
| [**real-time-vision-latency-bench**](https://github.com/SuyashMullick/real-time-vision-latency-bench) | • Stars: 1<br>• Forks: 0<br>• License: MIT | • Ubuntu: 22.04+<br>• C++: 20<br>• CUDA/ONNX Runtime | 1 | 1 |
| [**Latency-Aware Runtime**](https://github.com/SahibTaj/Edge-AI-Real-Time-Inference-Engine-Latency-Aware-Runtime-) | • Stars: 0<br>• Forks: 0<br>• License: 未声明 | • ONNX Runtime<br>• Python | 1 | 1 |
| [**JetDriveRT**](https://github.com/1569084106/JetDriveRT) | • Stars: 0<br>• Forks: 0<br>• License: MIT | • CUDA/TensorRT<br>• Jetson Orin Nano<br>• C++ | 1 | 1 |
| [**DAPPER**](https://github.com/4waiz/Dapper) | • Stars: 0<br>• Forks: 0<br>• License: 未声明 | • Python | 1 | 1 |
| [**OcularOne Scheduler**](https://github.com/dream-lab/ocularone-scheduler) | • Stars: 0<br>• Forks: 0<br>• License: Apache-2.0 | • Python | 1 | 1 |
| [**EdgeVision AI**](https://github.com/NikhileshRSahu/edge-vision-ai) | • Stars: 0<br>• Forks: 0<br>• License: 未声明 | | 1 | 1 |
| [**SENSEYE（账号拼写待核验）**](https://github.com/akashsingha850/SENSEYE-Resource-Aware-Visionary-Framework) | 失效 | | 1 | 1 |

## 3. 研究二：算法部署效能与自适应优化研究


| 仓库/项目 | 仓库信息 | 关键技术栈 | 概述 | 备注 |
|:---:|:---:|:---:|:---:|:---:|
| [**jetson_stats（jetson-stats）**](https://github.com/rbonghi/jetson_stats) | • Stars: 2633<br>• Forks: 332<br>• License: AGPL-3.0 | • Python | 1 | 1 |
| [**CNNPC**](https://github.com/IoTDATALab/CNNPC) | • Stars: 14<br>• Forks: 1<br>• License: 未声明 | | 1 | 1 |
| [**ApproxDet**](https://github.com/StarsThu2016/ApproxDet) | • Stars: 12<br>• Forks: 4<br>• License: 未声明 | • Faster R-CNN/R-FCN<br>• Python | 1 | 1 |
| [**AdaScale**](https://github.com/enyac-group/AdaScale) | • Stars: 5<br>• Forks: 1<br>• License: Apache-2.0 | • MXNet<br>• Python | 1 | 1 |
| [**PipeSD**](https://github.com/Ghanyunhe/PipeSD) | • Stars: 5<br>• Forks: 1<br>• License: 未声明 | | 1 | 1 |
| [**RAMS**](https://github.com/Kushalk0677/rams) | • Stars: 2<br>• Forks: 1<br>• License: MIT | • YOLOv8<br>• ONNX/TensorRT<br>• Python | 1 | 1 |
| [**EdgeAdapt**](https://github.com/JhalakSagar/EdgeAdapt_Jetson_Nano) | • Stars: 0<br>• Forks: 0<br>• License: 未声明 | • YOLOv5n<br>• TensorRT<br>• Jetson Nano<br>• Python | 1 | 1 |
| [**SENSEYE**](https://github.com/akashshingha850/SENSEYE-Resource-Aware-Visionary-Framework) | • Stars: 0<br>• Forks: 0<br>• License: 未声明 | | 1 | 1 |
| [**HCM-CELLM**](https://github.com/Juanliaoyuhua/HCM-CELLM) | • Stars: 0<br>• Forks: 0<br>• License: 未声明 | | 1 | 1 |

## 4. 研究三：算法跨平台部署框架设计研究与验证


| 仓库/项目 | 仓库信息 | 关键技术栈 | 概述 | 备注 |
|:---:|:---:|:---:|:---:|:---:|
| [**aerial-autonomy-stack**](https://github.com/JacopoPan/aerial-autonomy-stack) | • Stars: 644<br>• Forks: 109<br>• License: MIT | • Ubuntu: 24.04/26.04<br>• ROS: 2 Jazzy<br>• Python: 3.12<br>• CUDA/TensorRT | 1 | 1 |
| [**TypeFly**](https://github.com/TypeFly/TypeFly) | • Stars: 118<br>• Forks: 25<br>• License: Apache-2.0 | | 1 | 1 |


## 5. 无人机工程相关


| 仓库/项目 | 仓库信息 | 关键技术栈 | 概述 | 备注 |
|:---:|:---:|:---:|:---:|:---:|
| [**Prometheus**](https://github.com/amov-lab/Prometheus) | • Stars: 3291<br>• Forks: 467<br>• License: Apache-2.0 | • ROS: 1<br>• PX4<br>• C++ | 1 | 1 |
| [**GAAS**](https://github.com/generalized-intelligence/GAAS) | • Stars: 2096<br>• Forks: 461<br>• License: BSD-3-Clause | • Ubuntu: 18.04<br>• ROS: 1 Melodic<br>• PX4<br>• C++ | 1 | 1 |
| [**XTDrone**](https://github.com/robin-shaun/XTDrone) | • Stars: 1736<br>• Forks: 255<br>• License: MIT | • ROS: 1<br>• PX4/Gazebo<br>• Python/C++ | 1 | 1 |
| [**RotorS**](https://github.com/ethz-asl/rotors_simulator) | • Stars: 1508<br>• Forks: 788<br>• License: 未声明 | • ROS: 1<br>• Gazebo<br>• C++ | 1 | 1 |
| [**CERLAB-UAV-Autonomy**](https://github.com/Zhefan-Xu/CERLAB-UAV-Autonomy) | • Stars: 883<br>• Forks: 115<br>• License: MIT | • ROS: 1 | 1 | 1 |
| [**LV-DOT**](https://github.com/zhefan-xu/lv-dot) | • Stars: 517<br>• Forks: 55<br>• License: MIT | • Ubuntu: 18.04/20.04<br>• ROS: 1 Melodic/Noetic<br>• YOLO: 11<br>• C++ | 1 | 1 |
| [**onboard_detector**](https://github.com/Zhefan-Xu/onboard_detector) | • Stars: 384<br>• Forks: 38<br>• License: MIT | • Ubuntu: 18.04/20.04<br>• ROS: 1 Melodic/Noetic<br>• C++ | 1 | 1 |
| [**SpireCV**](https://github.com/amov-lab/SpireCV) | • Stars: 223<br>• Forks: 28<br>• License: Apache-2.0 | • CMake<br>• C++ | 1 | 1 |
| [**UAV-Navigation-System**](https://github.com/GaryLee1210/UAV-Navigation-System) | • Stars: 40<br>• Forks: 1<br>• License: 未声明 | • PX4/FAST-LIO2/DLIO/EGO-Planner<br>• C++ | 1 | 1 |
| [**multidrone-detection-tracking**](https://github.com/NTU-ICG/multidrone-detection-tracking) | • Stars: 33<br>• Forks: 3<br>• License: GPL-3.0 | • ROS: 1<br>• YOLOv5/TensorRT/Deep SORT<br>• C++/Python | 1 | 1 |
| [**Eva-Tracker**](https://github.com/Yue-0/Eva-Tracker) | • Stars: 20<br>• Forks: 1<br>• License: AGPL-3.0 | • Ubuntu: 20.04<br>• ROS: 1 Noetic<br>• TensorRT<br>• C++ | 1 | 1 |
| [**Albireo**](https://github.com/amirtaherin/albireo) | • Stars: 0<br>• Forks: 1<br>• License: MIT | | 1 | 1 |
| [**SkylarkOS**](https://github.com/AdmiralAki99/SkylarkOS) | 失效 | | 1 | 1 |
| [**CERIAR-UAV-Autonomy（用户提供链接）**](https://github.com/zhefan-Xu/CERIAR-UAV-Autonomy) | 失效 | | 1 | 1 |
| [**Albireo（另一候选链接）**](https://github.com/amirathaeirin/albireo) | 失效 | | 1 | 1 |

## 6. 其它


| 仓库/项目 | 仓库信息 | 关键技术栈 | 概述 | 备注 |
|:---:|:---:|:---:|:---:|:---:|
| [**rosnav-rl**](https://github.com/Arena-Rosnav/rosnav-rl) | • Stars: 104<br>• Forks: 9<br>• License: 未声明 | • ROS: 2 Humble<br>• Python: 3.10+ | 1 | 1 |
| [**Agile3D（MobiSys 2025）**](https://zenodo.org/records/15244648) | 非 GitHub 项目 | | 1 | 1 |
