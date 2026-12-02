"""Compatibility CLI; the research-one baseline entry point now lives in ``research1``."""

from uav01_experiments.research1.runners.pure_python import main

__all__ = ["main"]


if __name__ == "__main__":
    main()

