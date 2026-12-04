"""xray: read-only account research for the consent-signup project (#61-#63).

This package is deliberately separate from the signup assistant. It never opens a browser, never
posts, follows, likes or messages, and never downloads media. It turns a public account sample into
a local, testable growth report and a redacted brief for a model the operator chooses.
"""

from .brief import Brief, analyse, build_brief
from .models import Media, Post, Profile, Sample
from .parse import parse_post, parse_profile, parse_sample
from .report import Report, build_report, render_report, zone_for
from .store import ResearchStore

__all__ = [
    "Brief",
    "Media",
    "Post",
    "Profile",
    "Report",
    "ResearchStore",
    "Sample",
    "analyse",
    "build_brief",
    "build_report",
    "parse_post",
    "parse_profile",
    "parse_sample",
    "render_report",
    "zone_for",
]
