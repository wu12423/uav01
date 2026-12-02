#!/usr/bin/env bash
# Source this file to expose the Python packages currently present in UAV01.

_uav01_script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)" || return 1
_uav01_detected_root="$(cd -- "${_uav01_script_dir}/../.." && pwd -P)" || return 1

UAV01_ROOT="${UAV01_ROOT:-${_uav01_detected_root}}"
UAV01_DATA_ROOT="${UAV01_DATA_ROOT:-${UAV01_ROOT}/06_resources}"
UAV01_MODEL_ROOT="${UAV01_MODEL_ROOT:-${UAV01_ROOT}/10_thirdparty}"
UAV01_RESULTS_ROOT="${UAV01_RESULTS_ROOT:-${UAV01_DATA_ROOT}/results}"
export UAV01_ROOT UAV01_DATA_ROOT UAV01_MODEL_ROOT UAV01_RESULTS_ROOT

if [[ ! -d "${UAV01_DATA_ROOT}" ]]; then
    printf 'UAV01_DATA_ROOT does not exist; verify input configuration: %s\n' "${UAV01_DATA_ROOT}" >&2
fi
if [[ ! -d "${UAV01_MODEL_ROOT}" ]]; then
    printf 'UAV01_MODEL_ROOT does not exist; verify model configuration: %s\n' "${UAV01_MODEL_ROOT}" >&2
fi
if [[ ! -d "${UAV01_RESULTS_ROOT}" ]]; then
    printf 'UAV01_RESULTS_ROOT does not exist yet; no directory was created: %s\n' "${UAV01_RESULTS_ROOT}" >&2
fi

_uav01_python_roots=("${UAV01_ROOT}")
[[ -d "${UAV01_ROOT}/04_ros1_ws/src/uav01_ros" ]] && \
    _uav01_python_roots+=("${UAV01_ROOT}/04_ros1_ws/src")
[[ -f "${UAV01_ROOT}/04_ros1_ws/src/uav01_ros/src/uav01_ros/__init__.py" ]] && \
    _uav01_python_roots+=("${UAV01_ROOT}/04_ros1_ws/src/uav01_ros/src")

_uav01_new_pythonpath="${PYTHONPATH:-}"
for _uav01_path in "${_uav01_python_roots[@]}"; do
    case ":${_uav01_new_pythonpath}:" in
        *":${_uav01_path}:"*) ;;
        *)
            if [[ -n "${_uav01_new_pythonpath}" ]]; then
                _uav01_new_pythonpath="${_uav01_path}:${_uav01_new_pythonpath}"
            else
                _uav01_new_pythonpath="${_uav01_path}"
            fi
            ;;
    esac
done
export PYTHONPATH="${_uav01_new_pythonpath}"

unset _uav01_script_dir _uav01_detected_root _uav01_python_roots \
    _uav01_new_pythonpath _uav01_path
