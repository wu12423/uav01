#!/usr/bin/env bash
# Jetson/无人机计算机只读检查；仅创建同目录下的 Markdown 报告。
set -u
export PYTHONDONTWRITEBYTECODE=1
SCRIPT_DIR=$(cd -- "$(dirname -- "$0")" && pwd -P) || exit 1
REPORT="$SCRIPT_DIR/uav_hw_report_$(date +%Y%m%d_%H%M%S).md"
SYSTEM='' DEV='' PLATFORM='' ISSUES=''
clean() { printf '%s' "$1" | sed -e "s|$HOME|~|g" -e 's/|/\\|/g' | cut -c1-150; }
add() {
    local group=$1 name=$2 value=$3 state=$4 row
    row="| $(clean "$name") | $(clean "$value") | $state |"$'\n'
    case "$group" in system) SYSTEM+="$row";; dev) DEV+="$row";; platform) PLATFORM+="$row";; esac
    case "$state" in ERROR) ISSUES+="- $name：$state"$'\n';; esac
}
apt_pkg() {
    local result
    result=$(dpkg-query -W -f='${Version}' "$2" 2>/dev/null)
    [ -n "$result" ] && add "$3" "$1" "$result" OK || add "$3" "$1" '未安装' MISSING
}
path_check() {
    if [ -e "$2" ]; then add "$3" "$1" '已发现' OK; else add "$3" "$1" '未发现' MISSING; fi
}
cmd_check() {
    if command -v "$2" >/dev/null 2>&1; then add "$3" "$1" '已安装' OK
    else add "$3" "$1" '未发现' MISSING; fi
}
OS=$(sed -n 's/^PRETTY_NAME=//p' /etc/os-release | tr -d '"')
add system '操作系统' "$OS" OK
add system '内核 / 架构' "$(uname -r) / $(uname -m)" OK
if [ -r /proc/device-tree/model ]; then
    MODEL=$(tr -d '\0' < /proc/device-tree/model 2>/dev/null)
    add system 'Jetson 型号' "$MODEL" OK
else add system 'Jetson 型号' '未读到设备树型号' UNKNOWN; fi
if [ -r /etc/nv_tegra_release ]; then
    L4T=$(head -n 1 /etc/nv_tegra_release | cut -c1-120)
    add system 'L4T' "$L4T" OK
else add system L4T '未发现' MISSING; fi
apt_pkg JetPack nvidia-jetpack system
add system CPU "$(getconf _NPROCESSORS_ONLN 2>/dev/null || printf '?') 个逻辑核心" OK
add system '内存 / Swap' "$(free -h | awk '/^Mem:/{m=$2} /^Swap:/{print m " / " $2}')" OK
add system '磁盘剩余' "$(df -h / | awk 'NR==2{print $4}')" OK
if command -v nvidia-smi >/dev/null 2>&1; then
    GPU=$(nvidia-smi --query-gpu=name --format=csv,noheader 2>/dev/null | head -n 1)
    [ -n "$GPU" ] && add system GPU "$GPU" OK || add system GPU 'nvidia-smi 无结果；Jetson 可正常缺少该工具' UNKNOWN
else add system GPU 'Jetson 可正常缺少 nvidia-smi；以设备树型号为准' UNKNOWN; fi
if command -v nvcc >/dev/null 2>&1; then
    CUDA=$(nvcc --version 2>/dev/null | sed -n 's/.*release \([^,]*\),.*/\1/p' | head -n 1)
    [ -n "$CUDA" ] && add dev 'CUDA Toolkit' "$CUDA" OK || add dev 'CUDA Toolkit' '读取失败' ERROR
else add dev 'CUDA Toolkit' 'nvcc 未发现' MISSING; fi
apt_pkg cuDNN libcudnn8 dev
apt_pkg TensorRT libnvinfer8 dev
cmd_check trtexec trtexec dev
if command -v python3 >/dev/null 2>&1; then
    add dev Python "$(python3 --version 2>&1)" OK
    for spec in 'PyTorch:torch' 'Ultralytics:ultralytics' 'ONNX:onnx' 'ONNX Runtime:onnxruntime' 'OpenCV:opencv-python' 'NumPy:numpy' 'TensorRT Python:tensorrt'; do
        label=$(printf '%s' "$spec" | cut -d: -f1)
        package=$(printf '%s' "$spec" | cut -d: -f2)
        version=$(python3 -m pip show "$package" 2>/dev/null | sed -n 's/^Version: //p' | head -n 1)
        [ -n "$version" ] && add dev "$label" "$version" OK || add dev "$label" '未安装' MISSING
    done
else add dev Python '未发现' MISSING; fi
path_check 'ROS1 Noetic' /opt/ros/noetic dev
for spec in 'rospy:ros-noetic-rospy' 'roscpp:ros-noetic-roscpp' 'sensor_msgs:ros-noetic-sensor-msgs' 'cv_bridge:ros-noetic-cv-bridge' 'image_transport:ros-noetic-image-transport' 'catkin:ros-noetic-catkin' 'MAVROS:ros-noetic-mavros'; do
    apt_pkg "ROS $(printf '%s' "$spec" | cut -d: -f1)" "$(printf '%s' "$spec" | cut -d: -f2)" dev
done
cmd_check 'PX4 可执行文件' px4 platform
if command -v python3 >/dev/null 2>&1; then
    MAVSDK=$(python3 -m pip show mavsdk 2>/dev/null | sed -n 's/^Version: //p' | head -n 1)
    [ -n "$MAVSDK" ] && add platform MAVSDK "$MAVSDK" OK || add platform MAVSDK '未安装' MISSING
fi
if command -v nvpmodel >/dev/null 2>&1; then
    POWER=$(nvpmodel -q 2>/dev/null | awk 'NF{print; exit}')
    [ -n "$POWER" ] && add platform '电源模式' "$POWER" OK || add platform '电源模式' '无权限或读取失败' UNKNOWN
else add platform '电源模式' 'nvpmodel 未发现' MISSING; fi
if command -v jetson_clocks >/dev/null 2>&1; then
    CLOCK=$(jetson_clocks --show 2>/dev/null | awk 'NF{print; exit}')
    [ -n "$CLOCK" ] && add platform '时钟状态' "$CLOCK" OK || add platform '时钟状态' '未能只读查询' UNKNOWN
else add platform '时钟状态' 'jetson_clocks 未发现' MISSING; fi
if [ -d /sys/class/thermal ]; then
    TEMP=$(find /sys/class/thermal -maxdepth 2 -name temp -type f -print -quit 2>/dev/null)
    if [ -n "$TEMP" ]; then
        VALUE=$(cat "$TEMP" 2>/dev/null)
        [ -n "$VALUE" ] && add platform '温度采样' "$((VALUE / 1000)) °C（单个传感器）" OK || add platform '温度采样' '读取失败' UNKNOWN
    fi
fi
if command -v lsusb >/dev/null 2>&1; then
    USB=$(lsusb -t 2>/dev/null | grep -c '^ *|' || :)
    add platform 'USB 拓扑' "$USB 条拓扑记录；未读取设备序列号" OK
else add platform 'USB 拓扑' 'lsusb 未安装' MISSING; fi
if command -v lspci >/dev/null 2>&1; then
    PCI=$(lspci 2>/dev/null | wc -l)
    add platform PCIe "$PCI 条设备记录；未输出设备标识" OK
else add platform PCIe 'lspci 未安装' MISSING; fi
VIDEO=$(find /dev -maxdepth 1 -name 'video*' -printf '%f ' 2>/dev/null)
[ -n "$VIDEO" ] && add platform '摄像头接口' "$VIDEO" OK || add platform '摄像头接口' '未发现 /dev/video*' MISSING
SERIAL=$(find /dev -maxdepth 1 \( -name 'ttyACM*' -o -name 'ttyUSB*' -o -name 'ttyTHS*' \) -printf '%f ' 2>/dev/null)
[ -n "$SERIAL" ] && add platform '串口 / Pixhawk 候选接口' "$SERIAL；连接状态未验证" OK || add platform '串口 / Pixhawk 候选接口' '未发现候选设备节点' MISSING
CAN=$(find /sys/class/net -maxdepth 1 -name 'can*' -printf '%f ' 2>/dev/null)
[ -n "$CAN" ] && add platform 'CAN 接口' "$CAN" OK || add platform 'CAN 接口' '未发现' MISSING
NET=$(find /sys/class/net -mindepth 1 -maxdepth 1 -printf '%f ' 2>/dev/null)
add platform '网络接口名称' "$NET；未读取 IP/MAC" OK
cmd_check Docker docker platform
for spec in 'libcuda:libcuda.so' 'CUDA runtime:libcudart.so' 'TensorRT library:libnvinfer.so'; do
    label=$(printf '%s' "$spec" | cut -d: -f1)
    library=$(printf '%s' "$spec" | cut -d: -f2)
    if ldconfig -p 2>/dev/null | grep -Fq "$library"; then add platform "$label" '动态库已登记' OK
    else add platform "$label" '动态库未登记' MISSING; fi
done
for module in nvidia can mttcan; do
    if lsmod 2>/dev/null | grep -q "^$module "; then add platform "内核模块 $module" '已加载' OK
    else add platform "内核模块 $module" '未见加载记录' UNKNOWN; fi
done
if command -v systemctl >/dev/null 2>&1; then
    SERVICE=$(systemctl is-active nvargus-daemon 2>/dev/null || :)
    add platform '摄像头服务' "${SERVICE:-未检测到}；仅查询状态" UNKNOWN
fi
for workspace in "$HOME/04_ros1_ws" "$HOME/ros_ws" "$HOME/PX4-Autopilot"; do
    [ -d "$workspace" ] && add platform '常见工作目录' "$workspace" OK
done
if ! : > "$REPORT"; then printf '无法创建报告\n' >&2; exit 1; fi
{
    printf '# 环境检测报告\n\n## 1. 检测信息\n\nJetson / 机载端；%s。仅执行只读检查。\n\n' "$(date '+%Y-%m-%d %H:%M:%S %z')"
    printf '## 2. 环境概览\n\n| 检查项目 | 检测结果 | 状态 |\n|---|---|---|\n%s\n' "$SYSTEM"
    printf '## 3. 系统与硬件\n\n系统、Jetson 型号、L4T、JetPack、CPU、内存、磁盘与 GPU 见上表。\n\n'
    printf '## 4. 开发与运行环境\n\n| 检查项目 | 检测结果 | 状态 |\n|---|---|---|\n%s\n' "$DEV"
    printf '## 5. 平台专项检查\n\n| 检查项目 | 检测结果 | 状态 |\n|---|---|---|\n%s\n' "$PLATFORM"
    printf '## 6. 详细检测记录\n\n外设仅检查接口节点和工具安装；网络仅列接口名称。未读取序列号、IP/MAC、环境变量值或私人目录。未启动 ROS、PX4、Docker、模型推理或性能测试。\n\n'
    printf '## 7. 检测总结\n\n'
    if [ -n "$ISSUES" ]; then printf '检查失败：\n\n%s\n' "$ISSUES"; else printf '没有检查命令错误；MISSING 为未发现的组件或接口，不代表硬件故障。\n\n'; fi
    printf 'OK 仅表示查到信息。摄像头、Pixhawk、ROS/MAVROS 通信和推理功能均未运行验证。\n'
} >> "$REPORT"
printf '报告已生成：~/07_scripts/%s\n' "$(basename -- "$REPORT")"
