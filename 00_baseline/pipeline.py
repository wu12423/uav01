"""Pure per-frame Baseline decision flow without I/O, ROS, or scheduling."""

from typing import Optional, Tuple

from .messages import DecisionState, Detection, PerceptionResult, select_target, state_from_target
from .policy import RulePolicy


def process_frame(perception: PerceptionResult, target_class: str,
                  policy: RulePolicy) -> Tuple[Optional[Detection], DecisionState, str]:
    """Select one target, build its decision state, and apply the fixed policy.

    The returned Detection is the original object from ``perception``; no second
    detection selection or copy is performed. The tuple order is selected target,
    decision state, and action.
    """
    selected = select_target(perception, target_class)
    state = state_from_target(perception, selected)
    action = policy.predict(state)
    return selected, state, action


__all__ = ["process_frame"]
