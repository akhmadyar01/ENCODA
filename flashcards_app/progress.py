"""Statistics calculations (pure functions: no Flask, no database).

Streak rules
    A streak is a run of consecutive days with at least one answer.
    The *current* streak still counts if the learner has not studied yet today but did
    yesterday, so it does not drop to 0 in the morning. Missing a whole day ends it.
"""
from datetime import date, timedelta

ALLOWED_PERIODS = (7, 30, 90)
DEFAULT_PERIOD = 30


def period_start(today: date, days: int) -> date:
    """First day of a period of `days` days that ends today."""
    return today - timedelta(days=days - 1)


def fill_days(rows, start: date, end: date) -> list:
    """One entry per day from start to end; days without answers get zeros.

    rows: objects with review_date (ISO text), total and correct.
    """
    by_date = {row["review_date"]: row for row in rows}
    days = []
    day = start
    while day <= end:
        row = by_date.get(day.isoformat())
        total = row["total"] if row else 0
        correct = (row["correct"] or 0) if row else 0
        days.append({"date": day, "total": total, "correct": correct,
                     "wrong": total - correct})
        day += timedelta(days=1)
    return days


def accuracy(total: int, correct: int):
    """Percent of correct answers, or None when there are no answers yet."""
    if total <= 0:
        return None
    return round(100 * correct / total)


def streaks(study_days, today: date) -> tuple:
    """Return (current_streak, best_streak) for a collection of dates with answers."""
    days = sorted(set(study_days))
    best = run = 0
    previous = None
    for day in days:
        run = run + 1 if previous is not None and (day - previous).days == 1 else 1
        best = max(best, run)
        previous = day

    studied = set(days)
    day = today if today in studied else today - timedelta(days=1)
    current = 0
    while day in studied:
        current += 1
        day -= timedelta(days=1)
    return current, best


def parse_dates(iso_dates) -> list:
    """Convert ISO strings to dates, skipping damaged values."""
    parsed = []
    for text in iso_dates:
        try:
            parsed.append(date.fromisoformat(text))
        except (TypeError, ValueError):
            continue
    return parsed
