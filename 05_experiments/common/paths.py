"""Resolve project paths from this source file, not shell environment variables."""

from pathlib import Path


# ``paths.py`` is ``<project>/05_experiments/common/paths.py``.  Deriving all
# locations from this file makes commands independent of the shell's cwd and
# of exported ``UAV01_*`` variables.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = PROJECT_ROOT / "06_resources"
MODEL_ROOT = PROJECT_ROOT / "10_thirdparty"
# ``results`` is for new runs; the similarly named ``results_old`` is the frozen
# historical evidence tree and must never receive new output.
RESULTS_ROOT = DATA_ROOT / "results"
HISTORICAL_RESULTS_ROOT = DATA_ROOT / "results_old"


def project_root() -> Path:
    return PROJECT_ROOT


def data_root() -> Path:
    return DATA_ROOT


def model_root() -> Path:
    return MODEL_ROOT


def _overlaps(left: Path, right: Path) -> bool:
    return left == right or left in right.parents or right in left.parents


def _within(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def results_root() -> Path:
    """Return the dedicated, project-local root for newly generated results."""
    return RESULTS_ROOT


def safe_results_path(path) -> Path:
    """Resolve a project-relative output path under ``06_resources/results``."""
    raw = Path(path).expanduser()
    candidate = (raw if raw.is_absolute() else project_root() / raw).resolve()
    root = results_root()
    if not _within(candidate, root):
        raise ValueError(f"experiment output must be under {root}: {candidate}")
    if _overlaps(candidate, model_root()):
        raise ValueError(f"experiment output must not overlap model root: {candidate}")
    if _overlaps(candidate, HISTORICAL_RESULTS_ROOT):
        raise ValueError(f"experiment output must not overlap historical results: {candidate}")
    return candidate


__all__ = ["data_root", "model_root", "project_root", "results_root", "safe_results_path"]

