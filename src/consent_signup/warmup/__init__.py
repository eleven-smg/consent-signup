"""Warm-up planning and the offline runner core (#64, #65).

The planner turns a curve and a day count into a readable budget. The runner owns the state file,
the resume rule and the budget arithmetic; its browser adapter is wired when the visible browser
layer lands (#6/#14).
"""

from .planner import (
    ACTION_CEILING,
    CURVES,
    FOLLOW_CEILING,
    LIKE_CEILING,
    AccountPlan,
    DayPlan,
    WarmupPlan,
    WarmupRequest,
    plan,
    render_plan,
)
from .runner import (
    E_WARMUP_BUDGET,
    E_WARMUP_PLAN_CHANGED,
    E_WARMUP_STATE,
    ActionResult,
    Executor,
    RunnerError,
    RunnerState,
    SlotRequest,
    SpendResult,
    clean_account_id,
    peek,
    plan_hash,
    resume,
    spend,
    state_path,
    status,
)

__all__ = [
    "ACTION_CEILING",
    "CURVES",
    "E_WARMUP_BUDGET",
    "E_WARMUP_PLAN_CHANGED",
    "E_WARMUP_STATE",
    "FOLLOW_CEILING",
    "LIKE_CEILING",
    "AccountPlan",
    "ActionResult",
    "DayPlan",
    "Executor",
    "RunnerError",
    "RunnerState",
    "SlotRequest",
    "SpendResult",
    "WarmupPlan",
    "WarmupRequest",
    "clean_account_id",
    "peek",
    "plan",
    "plan_hash",
    "render_plan",
    "resume",
    "spend",
    "state_path",
    "status",
]
