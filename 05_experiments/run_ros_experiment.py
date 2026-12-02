"""Compatibility CLI; the research-one ROS entry point now lives in ``research1``."""

from uav01_experiments.research1.runners.ros_experiment import decision, main, perception, replay

__all__ = ["decision", "main", "perception", "replay"]


if __name__ == "__main__":
    main()

