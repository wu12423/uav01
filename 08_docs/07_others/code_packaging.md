压缩命令：

```bash
tar -C ~/wuprojects/uav01 -czvf ~/wuprojects/uav01_$(date +%Y%m%d_%H%M%S).tar.gz --exclude='*/__pycache__' --exclude='*.py[cod]' --exclude='*.egg-info' --exclude='*/.pytest_cache' --exclude='*.coverage*' --exclude='*/.mypy_cache' --exclude='*/.ruff_cache' --exclude='*/build' --exclude='*/dist' --exclude='04_ros1_ws/build' --exclude='04_ros1_ws/devel' --exclude='04_ros1_ws/logs' --exclude='04_ros1_ws/install' --exclude='04_ros1_ws/.catkin_tools' --exclude='04_ros1_ws/src/CMakeLists.txt' --exclude='06_resources/results' --exclude='06_resources/results_old' --exclude='07_scripts/cuda_test' --exclude='07_scripts/cudnn_test' --exclude='07_scripts/*_report_*.md' --exclude='08_docs/01_environment/uav_hw_report_*.md' --exclude='08_docs/01_environment/uav_hw_report_*.txt' 00_baseline 01_collaboration 02_adaptive 03_deployment 04_ros1_ws 05_experiments 06_resources 07_scripts 08_docs 09_others/.gitkeep 10_thirdparty/README.md .gitignore LICENSE README.md AGENTS.md
```

解压命令：

```bash
tar -C ~/wuprojects/uav01 -xzvf ~/wuprojects/uav01_YYYYMMDD_HHMMSS.tar.gz
```

结果压缩命令：

```bash
tar -C ~/wuprojects/uav01/06_resources -czvf ~/wuprojects/uav01_results_$(date +%Y%m%d_%H%M%S).tar.gz results results_old
```

结果解压命令：

```bash
tar -C ~/wuprojects/uav01/06_resources -xzvf ~/wuprojects/uav01_results_YYYYMMDD_HHMMSS.tar.gz
```