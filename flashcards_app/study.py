"""Study sessions (flip mode and typing mode) and the daily goal."""
import random
import sqlite3
from datetime import date

from flask import (Blueprint, current_app, flash, g, redirect, render_template,
                   request, session, url_for)

from . import answers, grader, repository, scheduler
from .security import login_required, own_deck_or_404

bp = Blueprint("study", __name__)

MODES = ("flip", "type", "listen")
TYPED_MODES = ("type", "listen")
MAX_TYPED_LENGTH = 300


def goal_info() -> dict:
    """Progress towards the daily goal of the logged-in user (cards answered today)."""
    done = repository.count_reviews_on(g.user["id"], repository.today())
    return scheduler.goal_progress(done, g.user["daily_goal"])


def _due_card(deck_id: int):
    """The card named in the form, but only if it is in this deck and due today.

    Answers for cards that are not due (a double click, the back button, a forged
    request) are ignored, so a card can never be scored twice for the same review.
    """
    try:
        card_id = int(request.form.get("card_id", ""))
    except ValueError:
        return None
    card = repository.get_card(card_id)
    if card is None or card["deck_id"] != deck_id or card["next_review"] > repository.today():
        return None
    return card


def _own_card(deck_id: int):
    """Any card of this deck (practice mode ignores the due date)."""
    try:
        card = repository.get_card(int(request.form.get("card_id", "")))
    except ValueError:
        return None
    return card if card is not None and card["deck_id"] == deck_id else None


def _apply(card, correct: bool, mode: str) -> bool:
    """Move the card to its new Leitner box and log the answer."""
    new_box = scheduler.next_box(card["box"], correct)
    new_date = scheduler.next_review_date(new_box, date.today())
    try:
        repository.apply_review(card["id"], g.user["id"], card["deck_id"], correct, mode,
                                card["box"], new_box, new_date.isoformat())
    except sqlite3.Error:
        current_app.logger.exception("Could not save the answer")
        flash("err_db", "error")
        return False
    return True


def _practice() -> bool:
    """Practice mode: go through the whole deck again without touching the schedule."""
    return request.values.get("practice") == "1"


def _study_url(deck_id: int, mode: str):
    return url_for("study.study", deck_id=deck_id, mode=mode,
                   practice=1 if _practice() else None)


@bp.route("/decks/<int:deck_id>/study")
@login_required
def study(deck_id):
    deck = own_deck_or_404(deck_id)
    mode = request.args.get("mode", "flip")
    if mode not in MODES:
        mode = "flip"

    today = repository.today()
    if _practice():
        due_cards = repository.list_cards(deck_id)
        previous = session.get("practice_last")
        choices = [c for c in due_cards if c["id"] != previous] or due_cards
        card = random.choice(choices) if choices else None
        if card is not None:
            session["practice_last"] = card["id"]
    else:
        due_cards = repository.list_due_cards(deck_id, today)
        card = scheduler.next_card(due_cards, date.today())
    if card is None:
        return render_template(
            "study/done.html", deck=deck, goal=goal_info(), mode=mode,
            empty=repository.count_cards(deck_id) == 0,
            next_review=repository.next_due_date(deck_id, today))

    session.pop("last_result", None)
    return render_template(f"study/{mode}.html", deck=deck, card=card, mode=mode,
                           left=None if _practice() else len(due_cards),
                           goal=goal_info(), practice=_practice())


@bp.route("/decks/<int:deck_id>/study/answer", methods=("POST",))
@login_required
def answer(deck_id):
    """Flip mode: the learner says 'I knew it' (correct=1) or 'I didn't know' (correct=0)."""
    own_deck_or_404(deck_id)
    if not _practice():
        card = _due_card(deck_id)
        if card is not None:
            _apply(card, request.form.get("correct") == "1", "flip")
    return redirect(_study_url(deck_id, "flip"))


@bp.route("/decks/<int:deck_id>/study/check", methods=("POST",))
@login_required
def check(deck_id):
    """Typing mode: compare the typed answer with the back of the card.
    Listening mode: compare what was typed with the front (the text that was read aloud)."""
    own_deck_or_404(deck_id)
    mode = request.form.get("mode", "type")
    if mode not in TYPED_MODES:
        mode = "type"
    practice = _practice()
    card = _own_card(deck_id) if practice else _due_card(deck_id)
    to_study = redirect(_study_url(deck_id, mode))
    if card is None:
        return to_study

    typed = request.form.get("answer", "").strip()[:MAX_TYPED_LENGTH]
    if not typed:
        flash("err_answer_required", "error")
        return to_study

    exact = True
    if mode == "listen":
        correct, exact = grader.check_dictation(typed, card["front"])
    else:
        correct = answers.is_correct(typed, card["back"])
    if practice or _apply(card, correct, mode):
        session["last_result"] = {"card_id": card["id"], "typed": typed, "correct": correct,
                                  "mode": mode, "typo": correct and not exact}
    return redirect(url_for("study.result", deck_id=deck_id, practice=1 if practice else None))


@bp.route("/decks/<int:deck_id>/study/result")
@login_required
def result(deck_id):
    deck = own_deck_or_404(deck_id)
    data = session.get("last_result")
    card = repository.get_card(data["card_id"]) if data else None
    if card is None or card["deck_id"] != deck_id:
        return redirect(_study_url(deck_id, "type"))
    mode = data.get("mode", "type")
    practice = _practice()
    left = None if practice else len(repository.list_due_cards(deck_id, repository.today()))
    return render_template("study/result.html", deck=deck, card=card, data=data, mode=mode,
                           left=left, goal=goal_info(), practice=practice)


@bp.route("/goal", methods=("POST",))
@login_required
def set_goal():
    try:
        goal = int(request.form.get("goal", "").strip())
    except ValueError:
        goal = 0
    if not 1 <= goal <= 500:
        flash("err_goal_invalid", "error")
    else:
        try:
            repository.set_daily_goal(g.user["id"], goal)
        except sqlite3.Error:
            current_app.logger.exception("Could not save the daily goal")
            flash("err_db", "error")
        else:
            flash("flash_goal_saved", "success")
    return redirect(url_for("decks.dashboard"))
