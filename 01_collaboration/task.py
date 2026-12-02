"""Task records used by the offline scheduler simulator."""

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class TaskSpec:
    task_id: str
    run_id: str
    source_frame_index: int
    video_loop_index: int
    source_arrival_time_ms: float
    scheduler_arrival_time_ms: float
    actual_service_time_ms: float
    service_source: str
    service_sample_id: str = ""


@dataclass
class TaskView:
    """Fields visible to policy code. Actual service is intentionally absent."""

    task_id: str
    run_id: str
    source_frame_index: int
    video_loop_index: int
    source_arrival_time_ms: float
    scheduler_arrival_time_ms: float
    absolute_deadline_ms: float
    estimated_service_time_ms: Optional[float] = None
    predicted_finish_time_ms: Optional[float] = None
    task_status: str = "created"
    prediction_slack_ms: Optional[float] = None


@dataclass
class TaskRecord:
    """Engine-owned record; policy callbacks receive only ``view``."""

    spec: TaskSpec
    view: TaskView
    actual_finish_time_ms: Optional[float] = None
    service_start_time_ms: Optional[float] = None
    service_complete_time_ms: Optional[float] = None
    handoff_complete_time_ms: Optional[float] = None
    queue_wait_ms: Optional[float] = None
    estimated_at_admission_ms: Optional[float] = None
    estimated_at_start_ms: Optional[float] = None
    predicted_finish_at_admission_ms: Optional[float] = None
    terminal_status: Optional[str] = None

