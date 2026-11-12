压缩命令：

```bash
tar -C ~/ -czvf uav_project.tar.gz --exclude='.git' --exclude='*/.git' --exclude='__pycache__' --exclude='*/__pycache__' --exclude='*.pyc' 00_baseline 01_collaboration 02_adaptive 03_deployment 04_ros1_ws 05_experiments 06_resources 07_scripts 08_docs 09_others/.gitkeep 10_thirdparty/.gitkeep 10_thirdparty/README.md README.md .gitignore code_packaging.md
```

解压命令：

```bash
tar -xvzf uav_project.tar.gz -C ~/
```
