"""Shared test configuration (#12).

A ``live`` test reaches a real page, so it never runs by accident. It needs two variables, not
one, on purpose: ``CONSENT_LIVE_URL`` says where to go and ``CONSENT_LIVE_ACK=i-am-watching`` says
a human is present. One variable would let a stray export start a browser in CI.
"""

from __future__ import annotations

import pytest

from fakes import live_ready


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if live_ready():
        return
    skip = pytest.mark.skip(
        reason="live test: set CONSENT_LIVE_URL and CONSENT_LIVE_ACK=i-am-watching"
    )
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip)
