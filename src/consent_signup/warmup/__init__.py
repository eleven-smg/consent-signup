"""Warm-up planning: a readable day-by-day budget (#64).

Warm-up is a session policy, not a per-account override (#48). This module turns "14 days, gentle"
into counts and slots the operator can read before anything runs. It never opens a browser and never
touches a live account.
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

__all__ = [
    "ACTION_CEILING",
    "CURVES",
    "FOLLOW_CEILING",
    "LIKE_CEILING",
    "AccountPlan",
    "DayPlan",
    "WarmupPlan",
    "WarmupRequest",
    "plan",
    "render_plan",
]
