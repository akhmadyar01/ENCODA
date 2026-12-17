"""Timed tests: set up, take, submit and see the result."""
import sqlite3
from datetime import datetime

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template,
                   request, url_for)

from . import exam, repository
from .security import login_required, own_deck_or_404

bp = Blueprint("exam", __name__)

ISO = "%Y-%m-%dT%H:%M:%S"


def _own_exam_or_404(exam_id: int):
    row = repository.get_exam(exam_id)
    if row is None or row["user_id"] != g.user["id"]:
        abort(404)
    return row


def _parse(text: str) -> datetime:
    return datetime.strptime(text, ISO)


def _setup_form(deck, errors, form):
    cards = repository.list_cards(deck["id"])
    return render_template(
        "exam/setup.html", deck=deck, errors=errors, form=form,
        available=exam.available_types(cards), card_count=len(cards),
        defaults=exam.DEFAULT_POINTS, history=repository.list_exams(g.user["id"], deck["id"]))


@bp.route("/decks/<int:deck_id>/test", methods=("GET", "POST"))
@login_required
def setup(deck_id):
    deck = own_deck_or_404(deck_id)
    if request.method == "GET":
        cards = repository.list_cards(deck_id)
        form = {"minutes": "15", "count": str(min(10, max(1, len(cards))))}
        for qtype in exam.available_types(cards):
            form[f"use_{qtype}"] = "on"
            form[f"points_{qtype}"] = str(exam.DEFAULT_POINTS[qtype])
        for qtype in exam.TYPES:
            form.setdefault(f"points_{qtype}", str(exam.DEFAULT_POINTS[qtype]))
        return _setup_form(deck, {}, form)

    cards = repository.list_cards(deck_id)
    settings, errors = exam.validate_settings(request.form, cards)
    if errors:
        return _setup_form(deck, errors, request.form), 400

    questions = exam.build_questions(cards, settings)
    started = datetime.now().replace(microsecond=0)
    deadline = exam.deadline(started, settings["minutes"])
    try:
        exam_id = repository.create_exam(
            g.user["id"], deck, settings["minutes"], started.strftime(ISO),
            deadline.strftime(ISO), questions, exam.total(questions))
    except sqlite3.Error:
        current_app.logger.exception("Could not create the test")
        flash("err_db", "error")
        return redirect(url_for("exam.setup", deck_id=deck_id))
    return redirect(url_for("exam.take", exam_id=exam_id))


@bp.route("/tests/<int:exam_id>")
@login_required
def take(exam_id):
    row = _own_exam_or_404(exam_id)
    if row["finished_at"]:
        return redirect(url_for("exam.result", exam_id=exam_id))
    left = exam.seconds_left(_parse(row["deadline_at"]), datetime.now())
    if left == 0 and not exam.accepts_answers(_parse(row["deadline_at"]), datetime.now()):
        _finish(row, {})            # the learner came back after the time ran out
        return redirect(url_for("exam.result", exam_id=exam_id))
    return render_template("exam/take.html", exam=row, left=left,
                           questions=repository.list_exam_questions(exam_id))


def _answers_from_form(questions) -> dict:
    """Collect q<id> (choice or text) and q<id>_<n> (matching) from the form."""
    answers = {}
    for question in questions:
        key = f"q{question['id']}"
        if question["qtype"] == "match":
            count = len(question["payload"]["pairs"])
            answers[question["id"]] = [request.form.get(f"{key}_{i}", "") for i in range(count)]
        else:
            answers[question["id"]] = request.form.get(key, "")[:600]
    return answers


def _finish(row, answers: dict) -> float:
    questions = repository.list_exam_questions(row["id"])
    results, score = [], 0.0
    for question in questions:
        answer = answers.get(question["id"])
        earned = exam.score_question(question, answer) if answer is not None else 0.0
        results.append({"id": question["id"], "answer": answer, "earned": earned})
        score += earned
    score = round(score, 2)
    repository.finish_exam(row["id"], results, score, datetime.now().strftime(ISO))
    return score


@bp.route("/tests/<int:exam_id>/submit", methods=("POST",))
@login_required
def submit(exam_id):
    row = _own_exam_or_404(exam_id)
    if not row["finished_at"]:
        if exam.accepts_answers(_parse(row["deadline_at"]), datetime.now()):
            answers = _answers_from_form(repository.list_exam_questions(exam_id))
        else:
            answers = {}
            flash("test_time_over", "error")
        try:
            _finish(row, answers)
        except sqlite3.Error:
            current_app.logger.exception("Could not save the test result")
            flash("err_db", "error")
            return redirect(url_for("exam.take", exam_id=exam_id))
    return redirect(url_for("exam.result", exam_id=exam_id))


@bp.route("/tests/<int:exam_id>/result")
@login_required
def result(exam_id):
    row = _own_exam_or_404(exam_id)
    if not row["finished_at"]:
        return redirect(url_for("exam.take", exam_id=exam_id))
    questions = repository.list_exam_questions(exam_id)
    for question in questions:
        question["status"] = exam.status(question["earned"] or 0, question["points"])
    used = int((_parse(row["finished_at"]) - _parse(row["started_at"])).total_seconds())
    used = min(used, row["duration_minutes"] * 60)
    return render_template(
        "exam/result.html", exam=row, questions=questions,
        deck_alive=bool(row["deck_id"]) and repository.get_deck(row["deck_id"]) is not None,
        topics=exam.review_topics([{**q, "earned": q["earned"] or 0} for q in questions]),
        verdict=exam.verdict_key(row["score"], row["max_score"]),
        percent=round(100 * row["score"] / row["max_score"]) if row["max_score"] else 0,
        used_minutes=used // 60, used_seconds=used % 60)
