from __future__ import annotations

import re
from datetime import timedelta


_DURATION = re.compile(r"^(\d+)(s|m|h|d)$", re.I)


def parse_duration(raw: str) -> timedelta | None:
    match = _DURATION.fullmatch(raw.strip())
    if not match:
        return None
    amount, unit = int(match.group(1)), match.group(2).lower()
    seconds = amount * {"s": 1, "m": 60, "h": 3600, "d": 86400}[unit]
    if not 1 <= seconds <= 28 * 86400:
        return None
    return timedelta(seconds=seconds)


def validate_reason(reason: str) -> str | None:
    if not reason or not reason.strip():
        return "A reason is required."
    if len(reason) > 1000:
        return "Reason must be 1000 characters or fewer."
    return None
