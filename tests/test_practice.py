import sqlite3

import pytest


@pytest.fixture
def deck(user):
    user.make_deck("Verbs")
    user.make_card(1, "run", "бежать")
    return user


def row(app):
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.row_factory = sqlite3.Row
    return conn.execute("SELECT * FROM cards WHERE id = 1").fetchone()


def finish_today(h):
    h.post("/decks/1/study/answer", {"card_id": 1, "correct": "1"}, page="/decks")


def test_done_page_offers_practice(deck):
    finish_today(deck)
    html = deck.client.get("/decks/1/study").get_data(as_text=True)
    assert "practice=1" in html


def test_practice_shows_cards_that_are_not_due(deck):
    finish_today(deck)
    html = deck.client.get("/decks/1/study?practice=1").get_data(as_text=True)
    assert "run" in html and "Practice mode" in html


def test_practice_flip_does_not_change_schedule(app, deck):
    finish_today(deck)
    before = dict(row(app))
    deck.post("/decks/1/study/answer?practice=1", {"card_id": 1, "correct": "0"}, page="/decks")
    assert dict(row(app)) == before


def test_practice_type_does_not_change_schedule(app, deck):
    finish_today(deck)
    before = dict(row(app))
    r = deck.post("/decks/1/study/check?practice=1", {"card_id": 1, "answer": "wrong"}, page="/decks")
    assert r.status_code == 302 and "practice=1" in r.headers["Location"]
    assert dict(row(app)) == before
    assert deck.client.get("/decks/1/study/result?practice=1").status_code == 200


def test_practice_ignores_cards_of_other_decks(deck):
    deck.make_deck("Other")
    deck.make_card(2, "a", "b")
    r = deck.post("/decks/1/study/check?practice=1", {"card_id": 2, "answer": "b"}, page="/decks")
    assert r.status_code == 302 and "result" not in r.headers["Location"]
