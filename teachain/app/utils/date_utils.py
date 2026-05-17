"""Date utilities shared across the application."""
from datetime import date


def next_quarter_start(today: date | None = None) -> date:
    """Return the first day of the next calendar quarter."""
    d = today or date.today()
    q = (d.month - 1) // 3 + 1          # current quarter (1-4)
    if q >= 4:
        return date(d.year + 1, 1, 1)
    return date(d.year, q * 3 + 1, 1)
