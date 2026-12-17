import re
import sqlite3
from datetime import datetime, timedelta

import pytest


@pytest.fixture
def deck(user):
    user.make_deck("Spanish")
    for i in range(1, 7):
        user.make_card(1, f"word{i}", f"answer{i}", tags="food" if i % 2 else "travel")
    return user


FORM = {"minutes": "15", "count": "6", "use_mc": "on", "points_mc": "1",
        "use_open": "on", "points_open": "3", "use_match": "on", "points_match": "2"}


def start(h, **extra):
    data = {**FORM, **extra}
    return h.post("/decks/1/test", data, page="/decks/1/test")


def db(app):
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.row_factory = sqlite3.Row
    return conn


def answer_everything_right(app, exam_id=1):
    """Build a form with the correct answer for every question."""
    import json
    form = {}
    for row in db(app).execute("SELECT * FROM exam_questions WHERE exam_id = ?", (exam_id,)):
        p = json.loads(row["payload"])
        key = f"q{row['id']}"
        if row["qtype"] == "mc":
            form[key] = str(p["correct"])
        elif row["qtype"] == "open":
            form[key] = p["back"]
        else:
            for left, _ in enumerate(p["pairs"]):
                form[f"{key}_{left}"] = str(p["order"].index(left))
    return form


def test_requires_login(client):
    assert client.get("/decks/1/test").status_code == 302
    assert client.get("/tests/1").status_code == 302


def test_setup_page_and_deck_button(deck):
    assert "Take a test" in deck.client.get("/decks/1").get_data(as_text=True)
    html = deck.client.get("/decks/1/test").get_data(as_text=True)
    assert "Multiple choice" in html and "Matching" in html


def test_small_deck_disables_types(user):
    user.make_deck("Tiny")
    user.make_card(1, "a", "b")
    html = user.client.get("/decks/1/test").get_data(as_text=True)
    assert "at least 4 cards" in html
    r = user.post("/decks/1/test", {"minutes": "5", "count": "1", "use_mc": "on", "points_mc": "1"},
                  page="/decks/1/test")
    assert r.status_code == 400


def test_invalid_settings_show_errors(deck):
    r = start(deck, minutes="0")
    assert r.status_code == 400 and "1 to 180" in r.get_data(as_text=True)
    r = start(deck, count="abc")
    assert r.status_code == 400


def test_start_shows_timer_and_questions(deck):
    r = start(deck)
    assert r.status_code == 302
    html = deck.client.get(r.headers["Location"]).get_data(as_text=True)
    assert 'id="exam-timer"' in html and html.count('class="panel question"') == 6
    assert 'data-left="900"' in html or 'data-left="89' in html


def test_perfect_score(app, deck):
    start(deck)
    form = answer_everything_right(app)
    r = deck.post("/tests/1/submit", form, page="/decks")
    assert r.headers["Location"].endswith("/tests/1/result")
    html = deck.client.get("/tests/1/result").get_data(as_text=True)
    assert "Your score is" in html and ">12</span> / 12" in html and "Nothing to review" in html


def test_empty_submission_scores_zero_and_suggests_topics(app, deck):
    start(deck)
    deck.post("/tests/1/submit", {}, page="/decks")
    html = deck.client.get("/tests/1/result").get_data(as_text=True)
    assert ">0</span> / 12" in html and "Topics (tags)" in html and "(no answer)" in html


def test_late_answers_are_ignored(app, deck):
    start(deck)
    conn = db(app)
    late = (datetime.now() - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%S")
    conn.execute("UPDATE exams SET deadline_at = ? WHERE id = 1", (late,))
    conn.commit()
    deck.post("/tests/1/submit", answer_everything_right(app), page="/decks")
    row = db(app).execute("SELECT score FROM exams WHERE id = 1").fetchone()
    assert row["score"] == 0


def test_opening_expired_test_finishes_it(app, deck):
    start(deck)
    conn = db(app)
    old = (datetime.now() - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%S")
    conn.execute("UPDATE exams SET deadline_at = ? WHERE id = 1", (old,))
    conn.commit()
    r = deck.client.get("/tests/1")
    assert r.status_code == 302 and r.headers["Location"].endswith("/result")


def test_cannot_submit_twice(app, deck):
    start(deck)
    deck.post("/tests/1/submit", answer_everything_right(app), page="/decks")
    deck.post("/tests/1/submit", {}, page="/decks")
    assert db(app).execute("SELECT score FROM exams WHERE id = 1").fetchone()["score"] == 12


def test_result_before_finish_redirects_to_test(deck):
    start(deck)
    r = deck.client.get("/tests/1/result")
    assert r.status_code == 302 and r.headers["Location"].endswith("/tests/1")


def test_other_user_gets_404(deck):
    start(deck)
    deck.logout()
    deck.register("bob@example.com", "bob", "secret123")
    assert deck.client.get("/tests/1").status_code == 404
    assert deck.client.get("/tests/1/result").status_code == 404
    assert deck.post("/tests/1/submit", {}, page="/decks").status_code == 404
    assert deck.client.get("/decks/1/test").status_code == 404


def test_history_lists_finished_tests(app, deck):
    start(deck)
    deck.post("/tests/1/submit", answer_everything_right(app), page="/decks")
    assert "Previous tests" in deck.client.get("/decks/1/test").get_data(as_text=True)


def test_deleting_deck_keeps_the_result_page(app, deck):
    start(deck)
    deck.post("/tests/1/submit", {}, page="/decks")
    deck.post("/decks/1/delete", {}, page="/decks")
    assert deck.client.get("/tests/1/result").status_code == 200
