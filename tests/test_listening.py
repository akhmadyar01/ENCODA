import sqlite3

import pytest

from flashcards_app import grader, speech


# ------------------------------------------------------------ language choice
@pytest.mark.parametrize("text,lang", [
    ("hello", "en-US"), ("привет", "ru-RU"), ("сәлем", "kk-KZ"), ("қазақ тілі", "kk-KZ"),
    ("Ұлы дала", "kk-KZ"), ("ғылым", "kk-KZ"), ("үй", "kk-KZ"), ("өмір", "kk-KZ"),
    ("һәм", "kk-KZ"), ("бақ", "kk-KZ"), ("лампа", "ru-RU"), ("мама mama", "ru-RU"), ("123", "en-US"), ("", "en-US"),
    (None, "en-US")])
def test_detect_lang(text, lang):
    assert speech.detect_lang(text) == lang


def test_detect_lang_fallback():
    assert speech.detect_lang("42", fallback="ru-RU") == "ru-RU"


# ------------------------------------------------------------ dictation check
def test_dictation_exact_ignores_case_and_edges():
    assert grader.check_dictation("  Hello! ", "hello") == (True, True)


def test_dictation_alternatives():
    assert grader.check_dictation("colour", "color; colour") == (True, True)
    assert grader.check_dictation("бегать", "бежать / бегать") == (True, True)


def test_dictation_forgives_small_typo_but_flags_it():
    assert grader.check_dictation("restaurnt", "restaurant") == (True, False)


def test_dictation_wrong_word():
    assert grader.check_dictation("cat", "car")[0] is False
    assert grader.check_dictation("dog", "elephant")[0] is False


# ------------------------------------------------------------------ routes
@pytest.fixture
def deck(user):
    user.make_deck("English")
    user.make_card(1, "restaurant", "ресторан", example="We eat at a restaurant.")
    return user


def db(app):
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.row_factory = sqlite3.Row
    return conn


def listen(h, typed, **extra):
    return h.post("/decks/1/study/check", {"card_id": 1, "answer": typed, "mode": "listen", **extra},
                  page="/decks")


def test_listen_page_hides_text_but_has_speaker(deck):
    html = deck.client.get("/decks/1/study?mode=listen").get_data(as_text=True)
    assert 'id="listen-play"' in html and 'data-lang="en-US"' in html
    assert 'data-rate="0.75"' in html
    assert "Listening mode" in html
    assert ">restaurant<" not in html          # the word is not printed on the page


def test_deck_page_offers_listening_and_speakers(deck):
    html = deck.client.get("/decks/1").get_data(as_text=True)
    assert "mode=listen" in html and 'class="speak-btn' in html


def test_flip_page_has_speaker_on_front_and_example(deck):
    html = deck.client.get("/decks/1/study?mode=flip").get_data(as_text=True)
    assert html.count('class="speak-btn') == 2
    assert 'data-speak="We eat at a restaurant."' in html


def test_listen_correct_answer_moves_card_and_logs_mode(app, deck):
    r = listen(deck, "Restaurant")
    assert r.status_code == 302 and r.headers["Location"].endswith("/study/result")
    card = db(app).execute("SELECT * FROM cards WHERE id = 1").fetchone()
    assert card["box"] == 2 and card["correct_count"] == 1
    assert db(app).execute("SELECT mode FROM review_log").fetchone()[0] == "listen"
    html = deck.client.get("/decks/1/study/result").get_data(as_text=True)
    assert "Correct!" in html and "What was said" in html and "ресторан" in html
    assert "We eat at a restaurant." in html


def test_listen_wrong_answer_goes_back_to_box_one(app, deck):
    listen(deck, "restaurant")
    deck.post("/decks/1/study/check", {"card_id": 1, "answer": "x", "mode": "listen"}, page="/decks")
    # second answer is ignored: the card is no longer due
    assert db(app).execute("SELECT COUNT(*) FROM review_log").fetchone()[0] == 1


def test_listen_wrong_text(app, deck):
    listen(deck, "forest")
    assert db(app).execute("SELECT box FROM cards").fetchone()[0] == 1
    html = deck.client.get("/decks/1/study/result").get_data(as_text=True)
    assert "Not quite" in html and "restaurant" in html


def test_listen_typo_is_accepted_with_a_note(deck):
    listen(deck, "restaurnt")
    html = deck.client.get("/decks/1/study/result").get_data(as_text=True)
    assert "Correct!" in html and "check the spelling" in html


def test_listen_empty_answer_is_refused(app, deck):
    r = listen(deck, "   ")
    assert r.status_code == 302 and "mode=listen" in r.headers["Location"]
    assert db(app).execute("SELECT COUNT(*) FROM review_log").fetchone()[0] == 0


def test_next_button_stays_in_listening_mode(deck):
    listen(deck, "restaurant")
    html = deck.client.get("/decks/1/study/result").get_data(as_text=True)
    assert "mode=listen" in html


def test_unknown_mode_falls_back_to_typing(app, deck):
    deck.post("/decks/1/study/check", {"card_id": 1, "answer": "ресторан", "mode": "hack"}, page="/decks")
    assert db(app).execute("SELECT mode FROM review_log").fetchone()[0] == "type"


def test_listening_practice_does_not_change_schedule(app, deck):
    before = dict(db(app).execute("SELECT * FROM cards").fetchone())
    deck.post("/decks/1/study/check?practice=1",
              {"card_id": 1, "answer": "restaurant", "mode": "listen"}, page="/decks")
    assert dict(db(app).execute("SELECT * FROM cards").fetchone()) == before


def test_listening_uses_kazakh_language_code(user):
    user.make_deck("Kazakh")
    user.make_card(1, "сәлем", "hello")
    html = user.client.get("/decks/1/study?mode=listen").get_data(as_text=True)
    assert 'data-lang="kk-KZ"' in html
