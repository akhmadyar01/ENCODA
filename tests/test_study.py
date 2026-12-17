import sqlite3
from datetime import date, timedelta

import pytest


def db(app):
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.row_factory = sqlite3.Row
    return conn


def card_row(app, card_id=1):
    return db(app).execute("SELECT * FROM cards WHERE id = ?", (card_id,)).fetchone()


def set_card(app, card_id, **columns):
    sets = ", ".join(f"{name} = ?" for name in columns)
    conn = db(app)
    conn.execute(f"UPDATE cards SET {sets} WHERE id = ?", (*columns.values(), card_id))
    conn.commit()


def iso(days):
    return (date.today() + timedelta(days=days)).isoformat()


@pytest.fixture
def deck(user):
    """Logged-in user with one deck (id 1) and one card 'run' (id 1)."""
    user.make_deck("Verbs")
    user.make_card(1, "run", "бежать; бегать", example="I run daily.")
    return user


def answer(h, card_id, correct, deck_id=1):
    return h.post(f"/decks/{deck_id}/study/answer",
                  {"card_id": card_id, "correct": correct}, page="/decks")


def check(h, card_id, typed, deck_id=1):
    return h.post(f"/decks/{deck_id}/study/check",
                  {"card_id": card_id, "answer": typed}, page="/decks")


# ------------------------------------------------------------ flip mode
def test_flip_page_shows_front_and_back(deck):
    page = deck.client.get("/decks/1/study").get_data(as_text=True)
    assert "run" in page and "бежать" in page and "I run daily." in page
    assert "Left today: <strong>1</strong>" in page


def test_correct_answer_moves_card_up_and_hides_it_today(deck, app):
    assert answer(deck, 1, "1").status_code == 302
    row = card_row(app)
    assert row["box"] == 2 and row["next_review"] == iso(2)
    assert row["correct_count"] == 1 and row["wrong_count"] == 0
    page = deck.client.get("/decks/1/study").get_data(as_text=True)
    assert "All done for today!" in page and iso(2) in page


def test_wrong_answer_sends_card_back_to_box_one(deck, app):
    set_card(app, 1, box=4, next_review=iso(-1))
    answer(deck, 1, "0")
    row = card_row(app)
    assert row["box"] == 1 and row["next_review"] == iso(1) and row["wrong_count"] == 1


def test_box_five_stays_in_box_five(deck, app):
    set_card(app, 1, box=5)
    answer(deck, 1, "1")
    row = card_row(app)
    assert row["box"] == 5 and row["next_review"] == iso(14)


def test_answers_are_logged(deck, app):
    answer(deck, 1, "1")
    log = db(app).execute("SELECT * FROM review_log").fetchall()
    assert len(log) == 1
    assert log[0]["correct"] == 1 and log[0]["mode"] == "flip"
    assert log[0]["box_before"] == 1 and log[0]["box_after"] == 2
    assert log[0]["review_date"] == date.today().isoformat()


def test_double_submit_is_counted_once(deck, app):
    answer(deck, 1, "1")
    answer(deck, 1, "1")   # e.g. a double click or the back button
    assert card_row(app)["box"] == 2
    assert db(app).execute("SELECT COUNT(*) FROM review_log").fetchone()[0] == 1


def test_future_card_cannot_be_answered(deck, app):
    set_card(app, 1, next_review=iso(3))
    answer(deck, 1, "1")
    assert card_row(app)["box"] == 1


def test_bad_card_ids_are_ignored(deck, app):
    for bad in ("abc", "", "999", "-1"):
        assert answer(deck, bad, "1").status_code == 302
    assert db(app).execute("SELECT COUNT(*) FROM review_log").fetchone()[0] == 0


def test_card_from_another_deck_is_ignored(deck, app):
    deck.make_deck("Other")
    deck.make_card(2, "swim", "плавать")          # card id 2 lives in deck 2
    answer(deck, 2, "1", deck_id=1)               # posted to deck 1
    assert card_row(app, 2)["box"] == 1


def test_most_overdue_and_difficult_card_is_shown_first(deck, app):
    deck.make_card(1, "walk", "идти")             # id 2
    deck.make_card(1, "jump", "прыгать")          # id 3
    set_card(app, 2, next_review=iso(-5))
    set_card(app, 3, wrong_count=4)               # priority 8 beats 5 days overdue
    page = deck.client.get("/decks/1/study").get_data(as_text=True)
    assert "jump" in page.split('class="flip-scene"')[1].split("</section>")[0]


def test_empty_deck_message(user):
    user.make_deck("Empty")
    page = user.client.get("/decks/1/study").get_data(as_text=True)
    assert "Add some cards to this deck first." in page


# ---------------------------------------------------------- typing mode
def test_type_mode_correct_answer(deck, app):
    response = check(deck, 1, "  БЕГАТЬ ")
    assert response.headers["Location"].endswith("/decks/1/study/result")
    page = deck.client.get("/decks/1/study/result").get_data(as_text=True)
    assert "Correct!" in page
    row = card_row(app)
    assert row["box"] == 2 and db(app).execute("SELECT mode FROM review_log").fetchone()[0] == "type"


def test_type_mode_wrong_answer_shows_right_one(deck, app):
    check(deck, 1, "swim")
    page = deck.client.get("/decks/1/study/result").get_data(as_text=True)
    assert "Not quite" in page and "бежать; бегать" in page and "swim" in page
    assert card_row(app)["box"] == 1 and card_row(app)["wrong_count"] == 1


def test_empty_typed_answer_is_not_counted(deck, app):
    response = check(deck, 1, "   ")
    assert response.headers["Location"].endswith("/decks/1/study?mode=type")
    page = deck.client.get("/decks/1/study?mode=type").get_data(as_text=True)
    assert "Type an answer first." in page
    assert db(app).execute("SELECT COUNT(*) FROM review_log").fetchone()[0] == 0


def test_type_page_loads_and_unknown_mode_falls_back_to_flip(deck):
    assert 'name="answer"' in deck.client.get("/decks/1/study?mode=type").get_data(as_text=True)
    assert 'id="flip-scene"' in deck.client.get("/decks/1/study?mode=hack").get_data(as_text=True)


def test_result_page_without_an_answer_redirects(deck):
    assert deck.client.get("/decks/1/study/result").status_code == 302


# --------------------------------------------------------- access rules
def test_study_requires_login_and_ownership(h):
    assert h.client.get("/decks/1/study").status_code == 302
    h.register()
    h.make_deck("Mine")
    h.make_card(1)
    h.logout()
    h.register("bob@example.com", "bob")
    assert h.client.get("/decks/1/study").status_code == 404
    assert answer(h, 1, "1").status_code == 404
    assert check(h, 1, "x").status_code == 404
    assert h.client.get("/decks/1/study/result").status_code == 404


def test_study_post_needs_csrf_token(deck):
    assert deck.client.post("/decks/1/study/answer", data={"card_id": 1, "correct": 1}).status_code == 400


# ----------------------------------------------------------- daily goal
def test_goal_counts_todays_answers_and_shows_on_dashboard(deck):
    page = deck.client.get("/decks").get_data(as_text=True)
    assert "<strong>0</strong> / 20 cards today" in page
    answer(deck, 1, "1")
    page = deck.client.get("/decks").get_data(as_text=True)
    assert "<strong>1</strong> / 20 cards today" in page


def test_goal_can_be_changed_and_is_validated(deck):
    deck.post("/goal", {"goal": "1"}, page="/decks")
    answer(deck, 1, "1")
    page = deck.client.get("/decks").get_data(as_text=True)
    assert "<strong>1</strong> / 1 cards today" in page and "Goal reached" in page

    for bad in ("0", "501", "abc", "", "-5", "2.5"):
        page = deck.post("/goal", {"goal": bad}, page="/decks", follow_redirects=True).get_data(as_text=True)
        assert "Enter a number from 1 to 500." in page
    assert "/ 1 cards today" in deck.client.get("/decks").get_data(as_text=True)


def test_box_chart_on_deck_page(deck):
    page = deck.client.get("/decks/1").get_data(as_text=True)
    assert "How well you know your cards" in page and "Study with flip cards" in page
    answer(deck, 1, "1")
    page = deck.client.get("/decks/1").get_data(as_text=True)
    assert page.count('class="box-count"') == 5
