# 系统基本环境搭建

## 1. 文档说明

### 1.1 目的

本文用于记录本项目在 `WSL2` 环境中的基础开发环境的搭建、配置与验证过程，并结合目标 Jetson Orin NX 实机环境，明确各软件组件的用途、版本关系与环境匹配原则。

本项目围绕智能无人系统中典型智能算法的协同交互、部署效能评估与自适应优化、跨平台部署与验证开展研究。工程上采用现有感知算法（如 `YOLO26`）与决策算法（如 `PPO`），构建`感知—决策—任务反馈`的基础运行链路，并在此基础上开展相关研究与实验验证。

主要涉及：

- 系统基础环境配置；
- Python / Conda 环境配置；
- NVIDIA GPU / CUDA / cuDNN 环境配置；
- ROS1 Noetic 环境配置。
- OpenCV / ROS 图像处理环境配置；
- PyTorch 环境配置；
- YOLO26 / Ultralytics 环境配置；
- ONNX / ONNX Runtime 环境配置；
- TensorRT 推理环境配置；
- 强化学习决策算法环境配置；

---

### 1.2 环境匹配原则

本项目采用“**WSL2 开发 + Jetson 部署验证**”的双环境开发方式。其中：

WSL2 主要负责代码开发、模型转换、功能验证；
Jetson 主要负责目标平台 TensorRT Engine 构建、真实硬件接入、ROS1 实机运行和最终部署验证。

当前开发环境与目标部署环境配置如下：

| 项目 | WSL2 开发环境 | Jetson 部署环境 | 匹配原则 |
|---|---|---|---|
| 操作系统 | Ubuntu 20.04 LTS WSL2 | Ubuntu 20.04 LTS ARM64 | 重点保持一致 |
| CPU 架构 | x86_64 | ARM64 / aarch64 | — |
| GPU | NVIDIA Laptop GPU | NVIDIA Jetson Orin NX | — |
| ROS | ROS1 Noetic | ROS1 Noetic | 重点保持一致 |
| ROS cv_bridge | ROS Noetic apt 包 | ROS Noetic apt 包 | 由 ROS 侧使用 |
| Python ROS 侧 | Python 3.8 | Python 3.8 | 重点保持一致 |
| Python DNN 侧 | 按需选择 | 默认不需要 | — |
| Python 其它 | 按需选择 | 按需选择 | — |
| Python 环境管理 | ROS Python 3.8 + Conda | ROS Python 3.8 + Conda/venv | — |
| OpenCV ROS 侧 | 系统 apt 安装 OpenCV 4.x | 系统 apt 安装 OpenCV 4.x | 以实机查询结果为准 |
| OpenCV DNN 侧 |  Conda / pip 环境 安装 opencv-python | 默认不需要 | — |
| PyTorch | 按 PC 硬件环境配置 | 默认不安装 | — |
| Ultralytics | 按 PC 硬件环境配置 | 默认不安装 | — |
| ONNX | 按 PC 硬件环境配置 | 可选 | 无需一致，注意 API 兼容 |
| ONNX Runtime | 按 PC 硬件环境配置 | 可选 | — |
| CUDA | 按 PC 硬件环境配置 | 11.4 | 无需一致 |
| cuDNN | 按 PC 硬件环境配置 | 8.6.0.166 | 无需一致 |
| TensorRT | 按 PC 硬件环境配置 | 8.5.2.2 | 无需一致，注意 API 兼容 |
| JetPack / L4T | 不适用 | JetPack 5.1.4 | — |
| 主要用途 | 开发、调试、模型转换、功能验证、Benchmark | Engine 构建、硬件接入、ROS1 实机运行、部署验证 | — |

### 1.3 环境匹配注意事项

#### 需要重点保持一致的部分

- Ubuntu 20.04 LTS
- ROS1 Noetic
- ROS Message / Topic / Service 定义
- Python ROS 侧 3.8

这些组件直接影响 ROS 节点代码在 WSL2 或其它平台与 Jetson 之间的迁移，因此应优先保持一致。

#### 建议保持一致的部分

- Python 其它 3.8
- OpenCV ROS 侧 4.x

Python 其它，如算法实现，使用其它版本还需要考虑与 Python ROS 侧的信息交互/兼容性，建议保持一致，减少部署时的兼容性问题。

OpenCV 虽不要求 WSL2 与 Jetson 使用完全一致的小版本，但 WSL2 开发时应尽量使用 Jetson 实机查询结果所对应的 OpenCV 4.x 基础 API，避免依赖较新版本才提供的接口。

#### 注意 API 兼容的部分

- ONNX
- TensorRT

ONNX 需注意 opset 版本，以便让 Jetson TensorRT 8.5.2.2 能解析对应的 opset 和算子，否则会导致推理错误。

TensorRT 不要求 WSL2 与 Jetson 版本完全一致，但 WSL2 上编写的 TensorRT 推理代码应避免使用目标机 TensorRT 8.5.2.2 不支持的 API。

#### 不需要跨平台保持一致的部分

- PyTorch
- Ultralytics
- CUDA
- cuDNN

这些组件只需保证各自所在平台内部兼容即可。

---

## 2. 基础环境配置

本章处理 Ubuntu/WSL2 的基础用户、软件源、Python 配置。

### 2.1 WSL2 用户配置

创建用户：

```bash
adduser [NEW_USERNAME]
```

将用户添加到 sudo 组：

```bash
usermod -aG sudo [NEW_USERNAME]
```

设置 WSL2 默认用户，写入 `/etc/wsl.conf`：

```bash
tee /etc/wsl.conf > /dev/null << 'EOF'
[user]
default=[NEW_USERNAME]
EOF
```

然后重新启动 WSL2 即可。

### 2.2 系统软件源与基础更新

备份当前软件源：

```bash
sudo cp -a /etc/apt/sources.list /etc/apt/sources.list.bak
```

以清华源为例，替换 `/etc/apt/sources.list` 内容：

```bash
sudo tee /etc/apt/sources.list > /dev/null << 'EOF'
deb https://mirrors.tuna.tsinghua.edu.cn/ubuntu/ focal main restricted universe multiverse
# deb-src https://mirrors.tuna.tsinghua.edu.cn/ubuntu/ focal main restricted universe multiverse
deb https://mirrors.tuna.tsinghua.edu.cn/ubuntu/ focal-updates main restricted universe multiverse
# deb-src https://mirrors.tuna.tsinghua.edu.cn/ubuntu/ focal-updates main restricted universe multiverse

deb https://mirrors.tuna.tsinghua.edu.cn/ubuntu/ focal-backports main restricted universe multiverse
# deb-src https://mirrors.tuna.tsinghua.edu.cn/ubuntu/ focal-backports main restricted universe multiverse

deb https://mirrors.tuna.tsinghua.edu.cn/ubuntu/ focal-security main restricted universe multiverse
# deb-src https://mirrors.tuna.tsinghua.edu.cn/ubuntu/ focal-security main restricted universe multiverse

# deb https://mirrors.tuna.tsinghua.edu.cn/ubuntu/ focal-proposed main restricted universe multiverse
# deb-src https://mirrors.tuna.tsinghua.edu.cn/ubuntu/ focal-proposed main restricted universe multiverse
EOF
```

更新软件源：

```bash
sudo apt update && sudo apt upgrade -y
```

### 2.3 Python 与 pip 基础配置

检查系统 Python：

```bash
python3 --version
```

```bash
command -v python3
```

```bash
python3 -m pip --version || true
```

如果系统缺少 pip，可安装 Ubuntu 提供的基础包：

```bash
sudo apt install python3-pip python3-venv -y
```

- 如单次使用镜像源时，命令指定：

```bash
python3 -m pip install <package-name> --index-url https://pypi.tuna.tsinghua.edu.cn/simple
```

- 如全局配置镜像源，可以显式创建配置目录和文件，以清华源为例：

```bash
mkdir -p ~/.config/pip
```

```bash
cat >~/.config/pip/pip.conf <<'EOF'
[global]
index-url = https://pypi.tuna.tsinghua.edu.cn/simple
trusted-host = pypi.tuna.tsinghua.edu.cn
timeout = 60
EOF
```

验证全局镜像源配置：

```bash
python3 -m pip config list
```

更新 pip：

```bash
python3 -m pip install --upgrade pip
```

---

## 3. NVIDIA / CUDA / cuDNN 环境配置

### 3.1 nvidia-smi 检查

确认 Windows 和 WSL2 均能识别 GPU。

在 Windows 主机、WSL2 Ubuntu 中执行：

```bash
nvidia-smi
```

预期结果：能够显示 GPU 型号、驱动版本和 CUDA Version，无报错。

### 3.2 CUDA Toolkit 安装

WSL2 GPU 访问首先依赖 Windows 主机上的 NVIDIA 驱动；WSL2 中不安装 Linux 显卡驱动。这里仅安装 CUDA Toolkit，版本按 PC 硬件和 Python 包选择，以 CUDA 12.6 为示例。

PyTorch、ONNX Runtime、TensorRT 的 Python 包可能自带对应 CUDA Runtime 和 cuDNN 运行时依赖。系统级 CUDA Toolkit / cuDNN 主要用于 nvcc 编译、自定义 CUDA 算子和源码开发，对当前项目属于推荐安装的开发环境，不是所有 Python 推理功能的绝对前置条件。

下载并安装 NVIDIA CUDA 的 WSL-Ubuntu 专用软件源：

```bash
wget -O ~/wuprojects/uav01/09_others/cuda-keyring_1.1-1_all.deb https://developer.download.nvidia.com/compute/cuda/repos/wsl-ubuntu/x86_64/cuda-keyring_1.1-1_all.deb
```

```bash
sudo dpkg -i ~/wuprojects/uav01/09_others/cuda-keyring_1.1-1_all.deb
```

```bash
sudo apt update
```

安装 CUDA Toolkit：

```bash
sudo apt install -y cuda-toolkit-12-6
```

注意：不要安装 cuda、cuda-drivers 等包含 Linux 显卡驱动的包，否则可能覆盖 WSL2 依赖的 Windows 侧驱动，导致 nvidia-smi 异常。

### 3.3 CUDA 环境变量配置

先在当前终端临时配置并验证：

```bash
export PATH=/usr/local/cuda-12.6/bin:$PATH
```

```bash
export LD_LIBRARY_PATH=/usr/local/cuda-12.6/lib64:$LD_LIBRARY_PATH
```

```bash
nvcc --version
```

确认无误后写入 ~/.bashrc：

```bash
echo 'export PATH=/usr/local/cuda-12.6/bin:$PATH' >> ~/.bashrc
```

```bash
echo 'export LD_LIBRARY_PATH=/usr/local/cuda-12.6/lib64:$LD_LIBRARY_PATH' >> ~/.bashrc
```

```bash
source ~/.bashrc
```

### 3.4 CUDA Toolkit 验证

确认 nvcc 版本与驱动支持的 CUDA 上限：

```bash
nvcc --version
```

```bash
nvidia-smi
```

预期结果：nvcc 能正常输出 Toolkit 版本；nvidia-smi 能正常识别 GPU。二者版本含义不同，不要求文本完全一致。

编译并运行一个简单的 CUDA 程序，确认 Toolkit 完整可用：

```bash
cat > ~/wuprojects/uav01/07_scripts/cuda_test.cu << 'EOF'
#include <cstdio>

__global__ void hello()
{
    printf("Hello from GPU\n");
}

int main()
{
    hello<<<1, 1>>>();
    cudaError_t err = cudaDeviceSynchronize();
    printf("cudaDeviceSynchronize: %s\n", cudaGetErrorString(err));
    return 0;
}
EOF
```

```bash
nvcc ~/wuprojects/uav01/07_scripts/cuda_test.cu -o ~/wuprojects/uav01/07_scripts/cuda_test
```

```bash
~/wuprojects/uav01/07_scripts/cuda_test
```

预期结果：输出 Hello from GPU 与 cudaDeviceSynchronize: no error，程序正常退出。

### 3.5 cuDNN 安装与验证

下载本地仓库安装包：

```bash
wget -O ~/wuprojects/uav01/09_others/cudnn-local-repo-ubuntu2004-9.6.0_1.0-1_amd64.deb https://developer.download.nvidia.com/compute/cudnn/9.6.0/local_installers/cudnn-local-repo-ubuntu2004-9.6.0_1.0-1_amd64.deb
```

安装仓库包：

```bash
sudo dpkg -i ~/wuprojects/uav01/09_others/cudnn-local-repo-ubuntu2004-9.6.0_1.0-1_amd64.deb
```

复制密钥：

```bash
sudo cp /var/cudnn-local-repo-ubuntu2004-9.6.0/cudnn-*-keyring.gpg /usr/share/keyrings/
```

更新源：

```bash
sudo apt update
```

安装：

```bash
sudo apt install -y cudnn-cuda-12
```

确认 cuDNN 安装情况：

```bash
dpkg -l | grep cudnn
```

编译并运行一个简单的 cuDNN 程序，确认头文件与动态库可用：

```bash
cat > ~/wuprojects/uav01/07_scripts/cudnn_test.c << 'EOF'
#include <cudnn.h>
#include <stdio.h>

int main()
{
    printf("cudnn version: %d.%d.%d\n", CUDNN_MAJOR, CUDNN_MINOR, CUDNN_PATCHLEVEL);

    cudnnHandle_t handle;
    cudnnStatus_t status = cudnnCreate(&handle);
    printf("cudnnCreate: %s\n", cudnnGetErrorString(status));
    cudnnDestroy(handle);
    return 0;
}
EOF
```

```bash
nvcc ~/wuprojects/uav01/07_scripts/cudnn_test.c -o ~/wuprojects/uav01/07_scripts/cudnn_test -lcudnn
```

```bash
~/wuprojects/uav01/07_scripts/cudnn_test
```

预期结果：输出 cuDNN 版本号，且 cudnnCreate 返回 CUDNN_STATUS_SUCCESS。

注意：PyTorch、ONNX Runtime、TensorRT 的 pip 包通常自带匹配的 CUDA Runtime 和 cuDNN 库，pip 环境中的推理不直接依赖本节安装的系统级 CUDA / cuDNN；系统级安装主要用于源码编译、自定义 CUDA 算子开发等场景。

---

## 4. ROS1 Noetic 环境

### 4.1 ROS1 安装

ROS 开发环境采用 Ubuntu 20.04 + ROS1 Noetic + 系统 Python 3.8，与目标 Jetson Orin NX 的 ROS 主环境保持一致。

安装 ROS 前需要按照 ROS 官方安装文档配置对应的软件源和密钥：

```bash
sudo apt update
```

```bash
sudo apt install -y curl gnupg lsb-release
```

创建 keyring 目录：

```bash
sudo mkdir -p /usr/share/keyrings
```

下载 ROS 软件源签名密钥，从 Ubuntu 密钥服务器获取：

```bash
gpg --keyserver 'hkp://keyserver.ubuntu.com:80' --recv-key C1CF6E31E6BADE8868B172B4F42ED6FBAB17C654
```

```bash
gpg --export C1CF6E31E6BADE8868B172B4F42ED6FBAB17C654 | sudo tee /usr/share/keyrings/ros-archive-keyring.gpg > /dev/null
```

添加 ROS1 软件源：

```bash
echo "deb [signed-by=/usr/share/keyrings/ros-archive-keyring.gpg] https://mirrors.tuna.tsinghua.edu.cn/ros/ubuntu $(lsb_release -sc) main" | sudo tee /etc/apt/sources.list.d/ros1.list
```

检查 ROS 软件源配置：

```bash
cat /etc/apt/sources.list.d/ros1.list
```

预期应包含：

```text
https://mirrors.tuna.tsinghua.edu.cn/ros/ubuntu focal main
```

更新软件包索引：

```bash
sudo apt update
```

安装 ROS1 Noetic Desktop Full，包含所有 ROS1 相关软件包，便于开发：

```bash
sudo apt install -y ros-noetic-desktop-full
```

加载环境：

```bash
source /opt/ros/noetic/setup.bash
```

验证：

```bash
rosversion -d
```

预期结果：输出 noetic。

### 4.2 rosdep

初始化 ROS 依赖解析工具，为后续 catkin 工作空间安装系统依赖。

如尚未安装：

```bash
sudo apt install -y python3-rosdep
```

考虑使用清华源，这里手动创建配置目录：

```bash
sudo mkdir -p /etc/ros/rosdep/sources.list.d/
```

下载初始化文件：

```bash
sudo curl -o /etc/ros/rosdep/sources.list.d/20-default.list https://mirrors.tuna.tsinghua.edu.cn/github-raw/ros/rosdistro/master/rosdep/sources.list.d/20-default.list
```

设置环境变量，让 rosdep update 使用清华源：

```bash
export ROSDISTRO_INDEX_URL=https://mirrors.tuna.tsinghua.edu.cn/rosdistro/index-v4.yaml
```

执行更新：

```bash
rosdep update
```

验证：

```bash
rosdep --version
```

预期结果：能够输出 rosdep 版本，rosdep update 没有未处理错误。

注意：如果 rosdep init 提示已经初始化，不要重复执行；直接执行 rosdep update。

### 4.3 catkin 工具

#### 目的

安装 ROS1 工作空间构建工具。

```bash
sudo apt install -y python3-catkin-tools
```

验证：

```bash
catkin --version
```

预期结果：能够输出 catkin_tools 版本。

### 4.4 创建 workspace

#### 目的

创建独立 ROS1 工作空间，避免直接修改 /opt/ros/noetic 下的系统文件。

```bash
mkdir -p ~/wuprojects/uav01/04_ros1_ws/src
```

进入工作空间：

```bash
cd ~/wuprojects/uav01/04_ros1_ws
```

初始化工作空间：

```bash
catkin init
```

构建工作空间：

```bash
catkin build
```

加载：

```bash
source devel/setup.bash
```

验证：

```bash
test -f devel/setup.bash && echo "catkin workspace: OK"
```

预期结果：生成 build、devel 和 logs 目录，并存在 devel/setup.bash。

### 4.5 OpenCV 与 cv_bridge

cv_bridge 是 ROS 图像消息与 OpenCV 图像之间的转换依赖。

注意：ROS 侧的 OpenCV 与 cv_bridge 应使用 Ubuntu / ROS apt 软件包体系，与 DNN 开发的 Conda 环境中的 opencv-python 相互独立。

安装系统 OpenCV 开发库：

```bash
sudo apt install -y libopencv-dev
```

安装 ROS cv_bridge：

```bash
sudo apt install -y ros-noetic-cv-bridge
```

加载 ROS：

```bash
source /opt/ros/noetic/setup.bash
```

确认 OpenCV：

```bash
pkg-config --modversion opencv4
```

验证系统 Python OpenCV：

```bash
python3 -c "import cv2; print('OpenCV:', cv2.__version__)"
```

验证 ROS Python：

```bash
python3 -c "import rospy; print('rospy: OK')"
```

验证 cv_bridge：

```bash
python3 -c "from cv_bridge import CvBridge; print('cv_bridge: OK')"
```

定位 ROS 包：

```bash
rospack find cv_bridge
```

预期结果：

- cv2 可以正常导入；
- rospy 可以正常导入；
- CvBridge 可以正常创建；
- rospack 能找到 cv_bridge。

### 4.6 ROS 图像相关组件

安装 ROS 图像传输相关包。

```bash
sudo apt install -y ros-noetic-image-transport ros-noetic-image-transport-plugins ros-noetic-image-view ros-noetic-rqt-image-view
```

加载 ROS：

```bash
source /opt/ros/noetic/setup.bash
```

确认安装：

```bash
rospack find image_transport
```

```bash
rospack find image_view
```

```bash
rospack find rqt_image_view
```

```bash
rospack find sensor_msgs
```

```bash
rosmsg show sensor_msgs/Image
```

预期结果：rospack 能返回 image_transport、image_view、rqt_image_view、sensor_msgs 的安装路径，rosmsg show 能返回 Image 消息的定义。

### 4.7 ROS 图像链路测试

本节用于简单验证 ROS Master、图像消息发布和图像话题通信是否正常，不依赖真实相机或 rosbag 文件。

终端 1：启动 ROS Master

```bash
source /opt/ros/noetic/setup.bash
```

```bash
roscore
```

终端 2：发布测试图像消息

打开新的终端：

```bash
source /opt/ros/noetic/setup.bash
```

使用 rostopic pub 周期性发布一个简单的 sensor_msgs/Image 消息：

```bash
rostopic pub -r 10 /camera/image_raw sensor_msgs/Image "header:
  seq: 0
  stamp: {secs: 0, nsecs: 0}
  frame_id: 'camera'
height: 1
width: 1
encoding: 'mono8'
is_bigendian: 0
step: 1
data: [0]"
```

该命令以约 10 Hz 的频率发布一个 1×1 像素的测试图像消息。

终端 3：检查图像话题

打开新的终端：

```bash
source /opt/ros/noetic/setup.bash
```

查看当前 ROS 话题：

```bash
rostopic list
```

预期能够看到：

```text
/camera/image_raw
```

检查话题类型：

```bash
rostopic type /camera/image_raw
```

预期结果：

```text
sensor_msgs/Image
```

检查消息频率：

```bash
rostopic hz /camera/image_raw
```

预期结果应接近：

average rate: 10 Hz

也可以查看一条实际消息：

```bash
rostopic echo -n 1 /camera/image_raw
```

预期能够正常输出 sensor_msgs/Image 消息内容。

本测试仅用于验证 ROS1 的基础图像消息通信链路，不代表真实相机、OpenCV、cv_bridge 或 Jetson Tegra/Argus 相机链路已经完成验证。真实图像链路将在后续项目实现阶段单独测试。

### 4.8 环境变量配置

让新开的终端能够自动加载 ROS1 和项目工作空间环境。

先验证当前工作空间：

```bash
source /opt/ros/noetic/setup.bash
```

```bash
source ~/04_ros1_ws/devel/setup.bash
```

```bash
echo "$ROS_DISTRO"
```

```bash
echo "$ROS_PACKAGE_PATH"
```

确认无误后，再写入 ~/.bashrc：

```bash
echo 'source /opt/ros/noetic/setup.bash' >> ~/.bashrc
```

```bash
echo 'source ~/wuprojects/uav01/04_ros1_ws/devel/setup.bash' >> ~/.bashrc
```

重新加载环境变量：

```bash
source ~/.bashrc
```

验证：

```bash
echo "$ROS_DISTRO"
```

```bash
echo "$ROS_PACKAGE_PATH"
```

预期结果：新终端中 ROS_DISTRO 为 noetic，并能够找到当前工作空间中的 ROS 包。

注意：如果工作空间尚未成功构建，不要提前写入其 devel/setup.bash；否则每次打开终端都可能出现路径错误。

---

## 5. DNN 侧基础环境配置

DNN 侧使用更高版本的 Python，这里使用 Conda 做环境管理。

#### 安装Conda 

以 Miniforge 为例，下面命令适用于 WSL2 Ubuntu 的 x86_64 环境：

```bash
curl -L -o ~/wuprojects/uav01/09_others/Miniforge3-Linux-x86_64.sh https://mirrors.tuna.tsinghua.edu.cn/github-release/conda-forge/miniforge/LatestRelease/Miniforge3-Linux-x86_64.sh
```

```bash
sha256sum ~/wuprojects/uav01/09_others/Miniforge3-Linux-x86_64.sh
```

```bash
bash ~/wuprojects/uav01/09_others/Miniforge3-Linux-x86_64.sh
```

安装目录建议使用默认值 ~/miniforge3。安装完成后激活 Conda 环境或者重开一个终端：

```bash
~/miniforge3/bin/conda init bash
```

```bash
source ~/.bashrc
```

#### 配置 .condarc 镜像源

创建 `.condarc`，使用清华源：

```bash
cat > ~/.condarc << 'EOF'
channels:
  - conda-forge
custom_channels:
  conda-forge: https://mirrors.tuna.tsinghua.edu.cn/anaconda/cloud
show_channel_urls: true
channel_priority: strict
EOF
```

```bash
conda clean -i
```

检查镜像源配置：

```bash
conda config --show-sources
```

```bash
conda config --show channels channel_priority show_channel_urls custom_channels
```

```bash
conda info
```

#### 创建 DNN 开发环境

Python ROS 侧使用 Ubuntu 20.04 默认 Python 版本 3.8。

DNN 开发环境不使用系统 3.8 环境，可以创建一个 Conda 环境，使用如 Python 3.12 的版本。

```bash
conda create -n dnn01 python=3.12 -y
```

```bash
conda activate dnn01
```

更新 pip：

```bash
python -m pip install --upgrade pip
```

- 删除默认环境的命令：

```bash
conda env remove -n dnn01 -y
```

## 6. PyTorch 环境配置

### 6.1 安装 Pytorch

确认在 DNN 开发环境的 conda 环境下：

```bash
conda activate dnn01
```

安装 PyTorch，这里与 PC 机硬件环境匹配，使用合适的版本，这里用的是 cuda 12.6 版本：

```bash
python -m pip install torch torchvision torchaudio --index-url https://pypi.tuna.tsinghua.edu.cn/simple
```

验证已安装版本：

```bash
python -m pip show torch torchvision torchaudio
```

### 6.2 CUDA 可用性验证

确认 PyTorch 能否通过 WSL2 访问 NVIDIA GPU。

```bash
python -c "import torch; print('torch:', torch.__version__); print('cuda available:', torch.cuda.is_available())"
```

### 6.3 GPU 信息验证

确认 PyTorch 识别到的 GPU 名称、数量和 CUDA Runtime 信息。

```bash
python - <<'PY'
import torch

print("torch version:", torch.__version__)
print("torch CUDA version:", torch.version.cuda)
print("CUDA available:", torch.cuda.is_available())
print("GPU count:", torch.cuda.device_count())

if torch.cuda.is_available():
    for index in range(torch.cuda.device_count()):
        print(index, torch.cuda.get_device_name(index))
PY
```

预期结果：GPU 数量至少为 1，并显示对应 GPU 设备名称。

### 6.4 简单 Tensor 运算测试

通过实际 GPU Tensor 运算确认 PyTorch 不仅能识别 GPU，而且能够执行 CUDA 计算。

```bash
python - <<'PY'
import torch

if not torch.cuda.is_available():
    raise SystemExit("CUDA is not available")

device = torch.device("cuda")
x = torch.rand((1024, 1024), device=device)
y = torch.rand((1024, 1024), device=device)
z = x @ y
torch.cuda.synchronize()

print("device:", z.device)
print("shape:", tuple(z.shape))
print("mean:", z.mean().item())
PY
```

预期结果：输出 device 为 cuda，矩阵形状为 (1024, 1024)，程序正常结束。

---

## 7. YOLO / Ultralytics 环境

### 7.1 拉取官方代码并安装

确认在 DNN 开发环境的 conda 环境下：

```bash
conda activate dnn01
```

从 Ultralytics 官方仓库拉取源码：

```bash
git clone https://github.com/ultralytics/ultralytics.git ~/wuprojects/uav01/10_thirdparty/ultralytics
```

```bash
cd ~/wuprojects/uav01/10_thirdparty/ultralytics
```

先预演依赖变更：

```bash
python -m pip install --dry-run -e .
```

检查输出是否计划替换已验证的 torch、torchvision 或其他关键包。确认安装计划后执行：

```bash
python -m pip install -e .
```

```bash
python -m pip check
```

验证实际导入路径与 PyTorch 状态：

```bash
python -c "import ultralytics, torch; print('ultralytics:', ultralytics.__version__, ultralytics.__file__); print('torch:', torch.__version__); print('CUDA:', torch.cuda.is_available())"
```

### 7.2 测试与推理验证

使用官方 Python API 加载 yolo26n 权重，对示例图片进行 CPU 推理：

```bash
cd ~/wuprojects/uav01/10_thirdparty/ultralytics
```

```bash
python - <<'PY'
from ultralytics import YOLO

model = YOLO("yolo26n.pt")
results = model("https://ultralytics.com/images/bus.jpg", device="cpu")
print("results:", len(results))
PY
```

再执行 GPU 推理：

```bash
python - <<'PY'
import torch
from ultralytics import YOLO

assert torch.cuda.is_available(), "PyTorch CUDA 不可用"
model = YOLO("yolo26n.pt")
results = model("https://ultralytics.com/images/bus.jpg", device=0)
torch.cuda.synchronize()
print("GPU:", torch.cuda.get_device_name(0))
print("results:", len(results))
PY
```

---

## 8. ONNX 环境

### 8.1 ONNX 安装

确认在 DNN 开发环境的 conda 环境下：

```bash
conda activate dnn01
```

安装 ONNX Python：

```bash
python -m pip install onnx
```

验证：

```bash
python -c "import onnx; print(onnx.__version__)"
```

### 8.2 ONNX Runtime 安装

安装 GPU 版本 ONNX Runtime。根据 PyTorch、CUDA Runtime、cuDNN版本选择 onnxruntime-gpu：

```bash
python -m pip uninstall -y onnxruntime
```

```bash
python -m pip uninstall -y onnxruntime-gpu
```

```bash
python -m pip install onnxruntime-gpu
```

验证安装：

```bash
python - <<'PY'
import onnxruntime as ort
print('ONNX Runtime Version:', ort.__version__)
print('Available Providers:', ort.get_available_providers())
PY
```

预期结果：除了 CPU 配置时，通常只会看到 CPUExecutionProvider，其他 GPU 配置中应包含 CUDAExecutionProvider。

### 8.3 ONNX 测试

将 5.2 节中的 yolo26n 权重导出为 ONNX 模型。注意实际迁移部署时，可能需要具体 opset 版本，此时需再命令中明确 opset 版本：

```bash
yolo export model=~/wuprojects/uav01/10_thirdparty/ultralytics/yolo26n.pt format=onnx [opset=<OPSET_VERSION>]
```

验证导出文件：

```bash
ls -lh ~/wuprojects/uav01/10_thirdparty/ultralytics/yolo26n.onnx
```

```bash
sha256sum ~/wuprojects/uav01/10_thirdparty/ultralytics/yolo26n.onnx
```

预期结果：生成 ONNX 文件 yolo26n.onnx，并能够记录其大小和 SHA256。

检查 ONNX 模型结构：

```bash
cd ~/wuprojects/uav01/10_thirdparty/ultralytics
```

```bash
python - <<'PY'
import onnx
model = onnx.load("yolo26n.onnx")
onnx.checker.check_model(model)
print("opset:", [item.version for item in model.opset_import])
print("inputs:", [item.name for item in model.graph.input])
print("outputs:", [item.name for item in model.graph.output])
PY
```

预期结果：onnx.checker.check_model 不报错，并能输出 opset、输入和输出名称。

### 8.4 ONNX Runtime 推理验证

使用 ONNX Runtime 创建 Session，确认模型在 GPU 上能够实际执行：

```bash
cd ~/wuprojects/uav01/10_thirdparty/ultralytics
```

```bash
python - <<'PY'
import onnxruntime as ort
session = ort.InferenceSession(
    "yolo26n.onnx",
    providers=['CUDAExecutionProvider', 'CPUExecutionProvider']
)
print("providers:", session.get_providers())
print("inputs:", [(item.name, item.shape, item.type) for item in session.get_inputs()])
print("outputs:", [(item.name, item.shape, item.type) for item in session.get_outputs()])
PY
```

预期结果：Session 创建成功，并输出模型的输入、输出和实际 Provider。

---

## 9. TensorRT 环境配置

TensorRT 在本项目中承担两类不同角色：

- WSL2：用于 TensorRT 推理代码开发、ONNX 转换验证、功能测试和 PC 端 Benchmark；
- Jetson Orin NX：用于目标平台 TensorRT Engine 构建、最终推理以及实机性能测试。

WSL2 与 Jetson 的 TensorRT 版本不要求完全一致，但项目中的 TensorRT 推理代码应兼容目标 Jetson 的 TensorRT 8.5.2.2。

同时，TensorRT Engine 与具体 GPU、TensorRT 版本及构建环境相关，因此 WSL2 中生成的 .engine 仅用于 PC 端验证，不直接部署到 Jetson。

### 9.1 TensorRT 安装

确认在 DNN 开发环境的 conda 环境下：

```bash
conda activate dnn01
```

根据 PC 机硬件环境安装合适的 TensorRT 版本：

```bash
python -m pip install tensorrt
```

### 9.2 TensorRT 验证

验证安装：

```bash
python -m pip show tensorrt
```

Python API 验证，确认 Python 能够导入 TensorRT：

```bash
python -c "import tensorrt as trt; print(trt.__version__)"
```

trtexec 验证，确认 TensorRT 命令行工具是否存在：

```bash
command -v trtexec
```

```bash
trtexec --version
```

如果已安装命令行工具，能够输出路径和版本；如果不存在，只能说明当前环境没有 trtexec，不等于 Python TensorRT API 不可用。

### 9.3 ONNX 转换为 TensorRT Engine

将 6.3 节中的 ONNX 模型转换为 TensorRT Engine。

当前 WSL2 环境通过 pip 安装 TensorRT，因此默认使用 TensorRT Python API 完成 Engine 构建。trtexec 不属于 pip 安装方式的默认组件，不作为本节的必要依赖：

首先确认 ONNX 模型存在：

```bash
cd ~
```

```bash
ls -lh ~/wuprojects/uav01/10_thirdparty/ultralytics/yolo26n.onnx
```

使用 TensorRT Python API 构建 Engine：

```bash
python - <<'PY'
from pathlib import Path
import tensorrt as trt

onnx_path = Path.home() / "wuprojects/uav01/10_thirdparty/ultralytics/yolo26n.onnx"
engine_path = Path.home() / "wuprojects/uav01/10_thirdparty/ultralytics/yolo26n.engine"

logger = trt.Logger(trt.Logger.WARNING)
builder = trt.Builder(logger)
network = builder.create_network(0)
parser = trt.OnnxParser(network, logger)

with open(onnx_path, "rb") as f:
    if not parser.parse(f.read()):
        for i in range(parser.num_errors):
            print(parser.get_error(i))
        raise RuntimeError("ONNX parse failed")

config = builder.create_builder_config()
data = builder.build_serialized_network(network, config)

with open(engine_path, "wb") as f:
    f.write(data)

print("Engine saved:", engine_path)
PY
```

验证：

```bash
ls -lh ~/wuprojects/uav01/10_thirdparty/ultralytics/yolo26n.engine
```

```bash
sha256sum ~/wuprojects/uav01/10_thirdparty/ultralytics/yolo26n.engine
```

预期结果：生成 Engine 文件，并能够记录文件大小和 SHA256。

### 9.4 TensorRT 推理测试

使用 TensorRT Python API 对 Engine 进行基本加载和性能测试。

```bash
python - <<'PY'
from pathlib import Path
import tensorrt as trt

engine_path = Path.home() / "wuprojects/uav01/10_thirdparty/ultralytics/yolo26n.engine"

logger = trt.Logger(trt.Logger.WARNING)
runtime = trt.Runtime(logger)

with open(engine_path, "rb") as f:
    engine = runtime.deserialize_cuda_engine(f.read())

if engine is None:
    raise RuntimeError("Failed to load TensorRT engine")

print("TensorRT version:", trt.__version__)
print("Engine loaded successfully")
print("IO tensors:", engine.num_io_tensors)
PY
```

预期结果：

- TensorRT Runtime 能够正常创建；
- Engine 能够成功加载；
- 输出 TensorRT 版本；
- 输出 Engine 的 IO Tensor 数量。

例如：

```text
TensorRT version: 11.3.0.99
Engine loaded successfully
IO tensors: 2
```

注意：本节仅用于验证当前 WSL2 环境中的 TensorRT Engine 能够正常构建和加载，不进行完整模型推理或性能 Benchmark。

WSL2 中生成的 Engine 只适用于当前 PC 环境验证，不代表 Jetson 部署兼容性。Jetson Orin NX 上应使用目标设备的 TensorRT 环境重新构建 Engine 并完成实际部署验证。

---

## 10. PPO / DDPG 等强化学习算法环境

本章在 WSL2 的 Conda 环境 dnn01 中准备决策算法依赖。Stable-Baselines3（SB3）已提供 PPO、DDPG、TD3、SAC、DQN 等算法；标准 PPO 和 DDPG 不需要分别安装独立算法包。Gymnasium 用于定义任务环境。以下命令是后续配置步骤，执行前先确认当前环境和依赖解析结果。

### 10.1 检查已有环境

先确认使用的是 dnn01，而不是 Conda base 或 ROS Noetic 的系统 Python：

```bash
conda activate dnn01
```

```bash
python3 -m pip show torch numpy stable-baselines3 gymnasium scipy
```

预期结果：Python 为 dnn01 中的 3.10；已安装的包显示版本。未安装的 SB3、Gymnasium 或 SciPy 会被 pip show 报告为未找到，这不代表 PyTorch 环境损坏。ROS Noetic 与 cv_bridge 仍由系统 Python 3.8 管理，不直接把系统 ROS 二进制扩展装入 dnn01。

### 10.2 安装 SB3 与 Gymnasium

先预览依赖解析结果：

```bash
python3 -m pip install --dry-run stable-baselines3 gymnasium
```

重点检查计划安装或替换的 PyTorch、NumPy、OpenCV 等包。若解析结果会替换现有 CUDA 版 PyTorch，先停止安装并选择与现有环境兼容的 SB3 版本；不要为了加入 PPO/DDPG 直接重装已可用的视觉推理栈。

确认后安装：

```bash
python3 -m pip install stable-baselines3 gymnasium
```

本项目的二维基础任务暂不需要 Atari、MuJoCo 或其它额外环境包，因此先不安装 SB3 的 extra 选项。后续需要 TensorBoard 记录训练曲线时，再按实验需要安装对应可选依赖。安装和版本固定应以实际解析、功能验证结果为准，不在本文预设未经验证的版本组合。

### 10.3 核对版本与算法入口

安装完成后检查包依赖：

```bash
python3 -m pip show stable-baselines3 gymnasium torch numpy scipy
```

```bash
python3 -m pip check
```

检查算法类和 Gymnasium 是否可导入；这一步只验证 Python 包入口，不训练策略：

```bash
python3 - <<'PY'
import gymnasium
from stable_baselines3 import PPO, DDPG, TD3, SAC

print("Gymnasium:", gymnasium.__version__)
print("PPO / DDPG / TD3 / SAC: import OK")
PY
```

预期结果：pip check 没有依赖冲突，算法类能够导入。导入成功只说明软件依赖基本就绪，不代表任务环境、策略效果或 GPU 训练已经验证。

### 10.4 测试

PPO 测试

```bash
python - <<'PY'
import gymnasium as gym
from stable_baselines3 import PPO

env = gym.make("CartPole-v1")

model = PPO(
    "MlpPolicy",
    env,
    verbose=0,
    device="cpu"
)

model.learn(total_timesteps=256)

obs, info = env.reset()
action, _ = model.predict(obs, deterministic=True)

print("PPO action:", action)
print("PPO: PASS")

env.close()
PY
```

DDPG 测试

```bash
python - <<'PY'
import gymnasium as gym
from stable_baselines3 import DDPG

env = gym.make("Pendulum-v1")

model = DDPG(
    "MlpPolicy",
    env,
    verbose=0,
    device="cuda"
)

model.learn(total_timesteps=256)

obs, info = env.reset()
action, _ = model.predict(obs, deterministic=True)

print("DDPG action:", action)
print("DDPG: PASS")

env.close()
PY
```

如果能顺利运行且没有报错，强化学习环境已基本配置完毕。

---

## 11. 配置 DNN 环境使用 ROS1 API

### 11.1 ROS Python API

ROS1 Noetic 在 Ubuntu 20.04 中主要使用系统 Python 3.8，而本项目的 DNN 环境采用独立 Conda Python。为避免额外的跨进程数据桥接，需要验证 Conda 环境能否直接调用系统 ROS1 Python API。

首先安装可能缺失的依赖：

```bash
python -m pip install pyyaml rospkg catkin_pkg defusedxml
```

执行导入测试：

```bash
python - <<'PY'
import rospy
from std_msgs.msg import String
from sensor_msgs.msg import Image

print("rospy: PASS")
print("ROS messages: PASS")
PY
```

### 11.2 NumPy 与 cv_bridge 兼容性

查看当前 NumPy 和 OpenCV 版本：

```bash
python -c "import numpy, cv2; print('NumPy:', numpy.__version__); print('OpenCV:', cv2.__version__)"
```

检查 cv_bridge 是否能够导入：

```bash
python -c "from cv_bridge import CvBridge; print('cv_bridge import: PASS')"
```

进一步验证图像转换功能：

```bash
python - <<'PY'
import numpy as np
from cv_bridge import CvBridge

bridge = CvBridge()
img = np.zeros((480, 640, 3), dtype=np.uint8)

msg = bridge.cv2_to_imgmsg(img, encoding="bgr8")
result = bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")

assert np.array_equal(img, result)
print("cv_bridge conversion: PASS")
PY
```

如果测试通过，则无需调整现有依赖；如果出现 NumPy ABI 不兼容或其他依赖错误：

```text
A module that was compiled using NumPy 1.x
cannot be run in NumPy 2.x

AttributeError: _ARRAY_API not found
```

该问题主要由系统预编译的 cv_bridge 扩展与 NumPy 2.x 的二进制接口不兼容引起。

将 NumPy 调整为 1.x，同时更换 OpenCV 版本与 ROS1 Noetic 匹配：

```bash
python -m pip install "numpy==1.26.4" "opencv-python==4.11.0.86"
```

根据降级安装中的错误提示，调整 NumPy 依赖项 ml-dtypes、contourpy 的版本：

```bash
python -m pip install "ml-dtypes==0.5.4" "contourpy==1.3.3"
```

检查依赖：

```bash
python -m pip check
```

预期：

```text
No broken requirements found.
```

上述版本组合为当前验证成功的环境配置，不代表所有 ROS1 或 AI 环境均必须使用相同版本。

进一步测试 BGR 图像转换为灰度图像：

```bash
python - <<'PY'
import numpy as np
from cv_bridge import CvBridge

bridge = CvBridge()

img = np.zeros((480, 640, 3), dtype=np.uint8)
msg = bridge.cv2_to_imgmsg(img, encoding="bgr8")

gray = bridge.imgmsg_to_cv2(
    msg,
    desired_encoding="mono8"
)

assert gray.shape == (480, 640)

print("Color conversion: PASS")
PY
```

### 11.3 ROS Topic 通信测试

在当前终端中启动 ROS Master：

```bash
roscore
```

新建终端，进入 dnn01 环境：

```bash
conda activate dnn01
```

启动测试发布节点：

```bash
python - <<'PY'
import rospy
from std_msgs.msg import String

rospy.init_node("conda_ros_test", anonymous=True)

pub = rospy.Publisher(
    "/conda_ros_test",
    String,
    queue_size=10
)

rate = rospy.Rate(1)

while not rospy.is_shutdown():
    pub.publish("Hello from Conda")
    rate.sleep()
PY
```

再新建一个终端，激活 dnn01 环境：

```bash
conda activate dnn01
```

执行：

```
rostopic echo /conda_ros_test
```

预期在该终端中能够持续接收到：

```text
data: "Hello from Conda"
```

测试完成后，删除新建的两个终端，原终端 Ctrl + C 终止。

测试结论： Conda 环境可以直接运行 ROS1 Python 节点，使用标准 ROS Topic 与其他节点通信，无需额外增加 Socket 桥接层。后续感知、决策模块可直接通过 ROS 消息接口完成数据交互。

## 12. ROS 感知—决策链路最小测试

测试链路

```text
图像输入
    ↓
YOLO 感知节点
    ↓
检测结果 Topic
    ↓
PPO/DDPG 决策节点
    ↓
动作指令 Topic
    ↓
控制输出监测节点
```

确保激活相关依赖：

```bash
cd ~
```

```bash
conda activate dnn01
```

```bash
source /opt/ros/noetic/setup.bash
```

写入脚本

```bash
cat > ~/wuprojects/uav01/07_scripts/baseline_smoke.py <<'EOF'
#!/usr/bin/env python3
import argparse
import json
import time

import cv2
import rospy
from cv_bridge import CvBridge
from sensor_msgs.msg import Image
from std_msgs.msg import String


def image_node(args):
    """发布测试图像。"""
    rospy.init_node("baseline_image")

    pub = rospy.Publisher(
        "/baseline/image", Image, queue_size=1
    )

    img = cv2.imread(args.image)
    if img is None:
        raise FileNotFoundError(args.image)

    bridge = CvBridge()
    rate = rospy.Rate(2)

    while not rospy.is_shutdown():
        msg = bridge.cv2_to_imgmsg(
            img, encoding="bgr8"
        )
        msg.header.stamp = rospy.Time.now()
        msg.header.frame_id = "camera"

        pub.publish(msg)
        rate.sleep()


def perception_node(args):
    """YOLO 感知与结果发布。"""
    from ultralytics import YOLO

    rospy.init_node("baseline_perception")

    bridge = CvBridge()
    model = YOLO(args.model)

    pub = rospy.Publisher(
        "/baseline/detections",
        String,
        queue_size=1
    )

    def callback(msg):
        img = bridge.imgmsg_to_cv2(
            msg, desired_encoding="bgr8"
        )

        t0 = time.perf_counter()

        result = model.predict(
            img,
            imgsz=640,
            device=args.device,
            verbose=False
        )[0]

        infer_ms = (
            time.perf_counter() - t0
        ) * 1000

        boxes = []
        for box in result.boxes:
            boxes.append({
                "cls": int(box.cls.item()),
                "conf": float(box.conf.item()),
                "xyxy": box.xyxy[0].tolist()
            })

        data = {
            "stamp": msg.header.stamp.to_sec(),
            "width": img.shape[1],
            "height": img.shape[0],
            "boxes": boxes,
            "infer_ms": infer_ms
        }

        pub.publish(String(data=json.dumps(data)))
        rospy.loginfo(
            "YOLO: %d objects, %.1f ms",
            len(boxes), infer_ms
        )

    rospy.Subscriber(
        "/baseline/image",
        Image,
        callback,
        queue_size=1,
        buff_size=2**24
    )

    rospy.spin()


def decision_node(args):
    """测试决策逻辑，不连接飞控。"""
    rospy.init_node("baseline_decision")

    pub = rospy.Publisher(
        "/baseline/action",
        String,
        queue_size=1
    )

    def callback(msg):
        data = json.loads(msg.data)
        boxes = data["boxes"]

        action = "HOLD"

        if boxes:
            target = max(
                boxes,
                key=lambda b: b["conf"]
            )

            x1, _, x2, _ = target["xyxy"]
            cx = (x1 + x2) / 2
            offset = cx / data["width"] - 0.5

            if offset < -0.1:
                action = "TARGET_LEFT"
            elif offset > 0.1:
                action = "TARGET_RIGHT"
            else:
                action = "TARGET_CENTER"

        output = {
            "stamp": data["stamp"],
            "action": action,
            "objects": len(boxes)
        }

        pub.publish(
            String(data=json.dumps(output))
        )

    rospy.Subscriber(
        "/baseline/detections",
        String,
        callback,
        queue_size=1
    )

    rospy.spin()


def monitor_node(args):
    """监测动作输出与图像信息年龄。"""
    rospy.init_node("baseline_monitor")

    def callback(msg):
        data = json.loads(msg.data)

        age_ms = (
            rospy.Time.now().to_sec()
            - data["stamp"]
        ) * 1000

        rospy.loginfo(
            "Action=%s | Objects=%d | "
            "Image age=%.1f ms",
            data["action"],
            data["objects"],
            age_ms
        )

    rospy.Subscriber(
        "/baseline/action",
        String,
        callback,
        queue_size=10
    )

    rospy.spin()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "node",
        choices=[
            "image",
            "perception",
            "decision",
            "monitor"
        ]
    )
    parser.add_argument(
        "--image", default="test.jpg"
    )
    parser.add_argument(
        "--model", default="model.pt"
    )
    parser.add_argument(
        "--device", default="0"
    )

    args = parser.parse_args(
        rospy.myargv()[1:]
    )

    nodes = {
        "image": image_node,
        "perception": perception_node,
        "decision": decision_node,
        "monitor": monitor_node
    }

    nodes[args.node](args)
EOF
```

然后按以下顺序启动：

终端一：ROS Master

```bash
roscore
```

终端二：动作监测节点

```bash
conda activate dnn01
```

```bash
python ~/wuprojects/uav01/07_scripts/baseline_smoke.py monitor
```

终端三：决策节点

```bash
conda activate dnn01
```

```bash
python ~/wuprojects/uav01/07_scripts/baseline_smoke.py decision
```

终端四：YOLO 感知节点

```bash
conda activate dnn01
```

```bash
python ~/wuprojects/uav01/07_scripts/baseline_smoke.py perception --model ~/wuprojects/uav01/10_thirdparty/ultralytics/yolo26n.pt --device 0
```

终端五：图像发布节点

```bash
conda activate dnn01
```

```bash
python ~/wuprojects/uav01/07_scripts/baseline_smoke.py image --image ~/wuprojects/uav01/10_thirdparty/ultralytics/bus.jpg
```

### 预期结果

启动全部节点后，各终端的预期运行情况如下：

| 终端 | 运行节点 | 预期结果 |
|---|---|---|
| 终端1 | ROS Master | 正常运行，提供 ROS 节点通信服务 |
| 终端2 | 监测节点 | 持续输出动作、目标数量及图像信息年龄 |
| 终端3 | 决策节点 | 正常接收检测结果并发布测试动作，无输出属正常情况 |
| 终端4 | YOLO 感知节点 | 持续输出检测目标数量及推理耗时 |
| 终端5 | 图像发布节点 | 按设定频率发布图像，无输出属正常情况 |

**感知节点输出示例：**

```text
YOLO: 5 objects, 9.3 ms
YOLO: 5 objects, 10.2 ms
```

**监测节点输出示例：**

```text
Action=TARGET_CENTER | Objects=5 | Image age=27.5 ms
Action=TARGET_CENTER | Objects=5 | Image age=29.7 ms
```

本次使用 `bus.jpg` 和 `yolo26n.pt` 测试，实际检测到 5 个目标，感知节点能够持续完成 YOLO 推理，监测节点能够接收到决策动作。图像信息年龄通常为几十毫秒，推理耗时存在一定波动。

**测试结论：** ROS 图像发布、YOLO 感知、检测结果传递、测试决策及动作监测均已正常运行，初步完成感知—决策 ROS 数据链路验证，为后续 Baseline 开发与 AoI、任务调度研究提供基础。