"""Statistics page. Charts are drawn in HTML/CSS by the template, so they are instant,
follow the interface language and the light/dark theme automatically."""
from datetime import date

from flask import Blueprint, g, render_template, request

from . import progress, repository, scheduler
from .security import login_required, own_deck_or_404

bp = Blueprint("stats", __name__)


def _filters() -> tuple:
    """Read ?deck= and ?days= from the URL; a deck must belong to the user."""
    deck_id = request.args.get("deck", type=int)
    if deck_id is not None:
        own_deck_or_404(deck_id)
    days = request.args.get("days", type=int)
    if days not in progress.ALLOWED_PERIODS:
        days = progress.DEFAULT_PERIOD
    return deck_id, days


def _bar_heights(days: list) -> list:
    """Add percentage heights so the template can draw bars without any maths."""
    biggest = max((d["total"] for d in days), default=0)
    for day in days:
        day["pct"] = round(100 * day["total"] / biggest) if biggest else 0
        day["correct_pct"] = round(100 * day["correct"] / day["total"]) if day["total"] else 0
    return days


@bp.route("/stats")
@login_required
def overview():
    deck_id, days = _filters()
    user_id = g.user["id"]
    today = date.today()
    start = progress.period_start(today, days)
    rows = repository.daily_review_stats(user_id, start.isoformat(), deck_id)
    period = _bar_heights(progress.fill_days(rows, start, today))

    total = sum(d["total"] for d in period)
    correct = sum(d["correct"] for d in period)
    study_days = progress.parse_dates(repository.review_dates(user_id, deck_id))
    current_streak, best_streak = progress.streaks(study_days, today)
    boxes = scheduler.box_stats(repository.user_box_counts(user_id, deck_id))

    return render_template(
        "stats.html", decks=repository.list_decks_with_counts(user_id),
        deck_id=deck_id, days=days, periods=progress.ALLOWED_PERIODS,
        period=period, boxes=boxes, has_data=bool(study_days), total=total,
        accuracy=progress.accuracy(total, correct),
        current_streak=current_streak, best_streak=best_streak,
        hardest=repository.hardest_cards(user_id, deck_id))
