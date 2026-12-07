"""Convert between the API's sleep window values and local wall-clock times.

The API takes start_utc / stop_utc as epoch seconds but only uses the time of
day (epoch modulo 86400, i.e. UTC time of day), so the window repeats daily.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta, tzinfo

DAY = 86400


def to_api(local: time, tz: tzinfo, today: date | None = None) -> int:
    """Local time of day -> API value (UTC seconds since midnight, as epoch)."""
    today = today or datetime.now(tz).date()
    dt = datetime.combine(today, local.replace(tzinfo=None)).replace(tzinfo=tz)
    return int(dt.timestamp()) % DAY


def from_api(value: int | float | None, tz: tzinfo, today: date | None = None) -> time | None:
    """API value -> local time of day."""
    if not isinstance(value, (int, float)):
        return None
    secs = int(value) % DAY
    today = today or datetime.now(UTC).date()
    utc = datetime.combine(today, time(0), tzinfo=UTC) + timedelta(seconds=secs)
    return utc.astimezone(tz).time().replace(microsecond=0, tzinfo=None)
