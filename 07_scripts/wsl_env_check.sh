#!/usr/bin/env bash
# 只读环境检查；仅创建同目录下的 Markdown 报告。
set -u
export PYTHONDONTWRITEBYTECODE=1
SCRIPT_DIR=$(cd -- "$(dirname -- "$0")" && pwd -P) || exit 1
PROJECT_DIR=$(cd -- "$SCRIPT_DIR/.." && pwd -P) || exit 1
REPORT="$SCRIPT_DIR/wsl_env_report_$(date +%Y%m%d_%H%M%S).md"
SYSTEM='' DEV='' PLATFORM='' ISSUES=''
clean() { printf '%s' "$1" | sed -e "s|$HOME|~|g" -e 's/|/\\|/g' | cut -c1-150; }
add() {
    local group=$1 name=$2 value=$3 state=$4 row
    row="| $(clean "$name") | $(clean "$value") | $state |"$'\n'
    case "$group" in system) SYSTEM+="$row";; dev) DEV+="$row";; platform) PLATFORM+="$row";; esac
    case "$state" in MISSING|ERROR) ISSUES+="- $name：$state"$'\n';; esac
}
pkg() {
    local result
    if [ -z "$DNN_PY" ]; then add dev "$1" 'dnn01 未发现' SKIPPED; return; fi
    result=$("$DNN_PY" -m pip show "$2" 2>/dev/null | sed -n 's/^Version: //p' | head -n 1)
    if [ -n "$result" ]; then add dev "$1" "$result" OK; else add dev "$1" '未安装' MISSING; fi
}
ros_pkg() {
    local result
    result=$(dpkg-query -W -f='${Version}' "$2" 2>/dev/null)
    if [ -n "$result" ]; then add dev "$1" "$result" OK; else add dev "$1" '未安装' MISSING; fi
}
asset() {
    local files first count
    files=$(find "$PROJECT_DIR/00_baseline" "$PROJECT_DIR/06_resources" "$PROJECT_DIR/07_scripts" "$PROJECT_DIR/10_thirdparty" -type f -iname "$2" -print 2>/dev/null)
    if [ -z "$files" ]; then add platform "$1" '未发现' MISSING; return; fi
    first=$(printf '%s\n' "$files" | head -n 1)
    count=$(printf '%s\n' "$files" | wc -l)
    add platform "$1" "$count 个；示例：$first" OK
}
OS=$(sed -n 's/^PRETTY_NAME=//p' /etc/os-release | tr -d '"')
add system '操作系统' "$OS" OK
KERNEL=$(uname -r)
case "$KERNEL" in *microsoft*|*Microsoft*|*WSL*) add system WSL 'WSL2 内核标识' OK;; *) add system WSL '未检测到' UNKNOWN;; esac
add system '内核 / 架构' "$KERNEL / $(uname -m)" OK
add system CPU "$(getconf _NPROCESSORS_ONLN 2>/dev/null || printf '?') 个逻辑核心" OK
add system '内存 / Swap' "$(free -h | awk '/^Mem:/{m=$2} /^Swap:/{print m " / " $2}')" OK
add system '磁盘剩余' "$(df -h / | awk 'NR==2{print $4}')" OK
if command -v nvidia-smi >/dev/null 2>&1; then
    GPU=$(nvidia-smi --query-gpu=name,driver_version --format=csv,noheader 2>/dev/null | head -n 1)
    [ -n "$GPU" ] && add system 'GPU / 驱动' "$GPU" OK || add system 'GPU / 驱动' '查询失败' ERROR
    CUDA_DRIVER=$(nvidia-smi 2>/dev/null | sed -n -e 's/.*CUDA UMD Version: \([^ ]*\).*/\1/p' -e 's/.*CUDA Version: \([^ ]*\).*/\1/p' | head -n 1)
    [ -n "$CUDA_DRIVER" ] && add system '驱动支持 CUDA' "$CUDA_DRIVER" OK || add system '驱动支持 CUDA' '未解析' UNKNOWN
else add system 'GPU / 驱动' 'nvidia-smi 不可用' MISSING; fi
if command -v nvcc >/dev/null 2>&1; then
    CUDA_TOOLKIT=$(nvcc --version 2>/dev/null | sed -n 's/.*release \([^,]*\),.*/\1/p' | head -n 1)
    [ -n "$CUDA_TOOLKIT" ] && add dev 'CUDA Toolkit' "$CUDA_TOOLKIT" OK || add dev 'CUDA Toolkit' '读取失败' ERROR
else add dev 'CUDA Toolkit' 'nvcc 未发现' MISSING; fi
CONDA_BIN=$(command -v conda 2>/dev/null || :)
CONDA_ROOT=''
if [ -n "$CONDA_BIN" ]; then
    CONDA_ROOT=$(cd -- "$(dirname -- "$CONDA_BIN")/.." && pwd -P 2>/dev/null || :)
    add dev Conda "$(conda --version 2>&1)" OK
    add dev 'Conda 环境' "$(conda env list 2>/dev/null | awk '!/^#/ && NF>1{print $1}' | paste -sd, -)" OK
else add dev Conda '未安装' MISSING; fi
[ -x /usr/bin/python3 ] && add dev '系统 Python' "$(/usr/bin/python3 --version 2>&1)" OK
if [ -n "$CONDA_ROOT" ] && [ -x "$CONDA_ROOT/bin/python" ]; then
    add dev 'Conda base Python' "$("$CONDA_ROOT/bin/python" --version 2>&1)" OK
fi
DNN_PY=''
if [ -n "$CONDA_ROOT" ] && [ -x "$CONDA_ROOT/envs/dnn01/bin/python" ]; then
    DNN_PY="$CONDA_ROOT/envs/dnn01/bin/python"
    add dev 'dnn01 Python' "$("$DNN_PY" --version 2>&1)" OK
else add dev 'dnn01 Python' '环境未发现' MISSING; fi
for spec in 'PyTorch:torch' 'torchvision:torchvision' 'Ultralytics:ultralytics' 'OpenCV:opencv-python' 'NumPy:numpy' 'SciPy:scipy' 'ONNX:onnx' 'ONNX Runtime GPU:onnxruntime-gpu' 'TensorRT Python:tensorrt' 'Stable-Baselines3:stable-baselines3' 'Gymnasium:gymnasium'; do
    pkg "$(printf '%s' "$spec" | cut -d: -f1)" "$(printf '%s' "$spec" | cut -d: -f2)"
done
if command -v trtexec >/dev/null 2>&1; then add dev trtexec "$(command -v trtexec)" OK; else add dev trtexec '未发现' MISSING; fi
[ -d /opt/ros/noetic ] && add dev 'ROS1 Noetic' '已安装' OK || add dev 'ROS1 Noetic' '未发现' MISSING
for spec in 'rospy:ros-noetic-rospy' 'roscpp:ros-noetic-roscpp' 'sensor_msgs:ros-noetic-sensor-msgs' 'geometry_msgs:ros-noetic-geometry-msgs' 'std_msgs:ros-noetic-std-msgs' 'cv_bridge:ros-noetic-cv-bridge' 'image_transport:ros-noetic-image-transport' 'catkin:ros-noetic-catkin' 'catkin_tools:python3-catkin-tools' 'rosdep:python3-rosdep' 'MAVROS:ros-noetic-mavros'; do
    ros_pkg "ROS $(printf '%s' "$spec" | cut -d: -f1)" "$(printf '%s' "$spec" | cut -d: -f2)"
done
if find "$PROJECT_DIR/04_ros1_ws" -maxdepth 3 -name package.xml -print -quit 2>/dev/null | grep -q .; then
    add platform 'ROS 工作空间' '发现功能包' OK
else add platform 'ROS 工作空间' '未发现功能包' MISSING; fi
asset 'PT 权重' '*.pt'
asset 'ONNX 模型' '*.onnx'
asset 'TensorRT engine' '*.engine'
asset '推理脚本' '*infer*.py'
asset 'Benchmark 脚本' '*benchmark*.py'
if ! : > "$REPORT"; then printf '无法创建报告\n' >&2; exit 1; fi
{
    printf '# 环境检测报告\n\n## 1. 检测信息\n\nWSL2 开发端；%s。仅检查系统信息、包元数据和项目文件名。\n\n' "$(date '+%Y-%m-%d %H:%M:%S %z')"
    printf '## 2. 环境概览\n\n| 检查项目 | 检测结果 | 状态 |\n|---|---|---|\n%s\n' "$SYSTEM"
    printf '## 3. 系统与硬件\n\n驱动支持的 CUDA 版本与本地 CUDA Toolkit 版本分别列出；检测成功不表示推理已验证。\n\n'
    printf '## 4. 开发与运行环境\n\n| 检查项目 | 检测结果 | 状态 |\n|---|---|---|\n%s\n' "$DEV"
    printf '## 5. 平台专项检查\n\n| 检查项目 | 检测结果 | 状态 |\n|---|---|---|\n%s\n' "$PLATFORM"
    printf '## 6. 详细检测记录\n\n包版本来自 pip / dpkg 元数据；模型和脚本只按文件名统计。未执行模型推理、训练、Benchmark、ROS 节点或 GPU Provider 检查。\n\n'
    printf '## 7. 检测总结\n\n'
    if [ -n "$ISSUES" ]; then printf '需要关注：\n\n%s\n' "$ISSUES"; else printf '未发现缺失项。\n\n'; fi
    printf 'OK 仅表示查到组件或文件。系统 Python 与 dnn01 Python 的 ROS 二进制扩展兼容性待后续运行验证。\n'
} >> "$REPORT"
printf '报告已生成：~/07_scripts/%s\n' "$(basename -- "$REPORT")"
