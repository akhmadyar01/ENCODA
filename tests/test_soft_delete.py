import sqlite3

import pytest

from flashcards_app import create_app, maintenance, repository


@pytest.fixture
def deck(user):
    user.make_deck("Verbs", is_public="on")
    user.make_card(1, "run", "бежать", tags="move")
    user.make_card(1, "eat", "есть")
    return user


def db(app):
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.row_factory = sqlite3.Row
    return conn


def fetch_post(h, url):
    """The way the page's JavaScript sends a delete or restore request."""
    return h.client.post(url, headers={"X-Requested-With": "fetch",
                                       "X-CSRF-Token": h.token("/decks")})


# ----------------------------------------------------------------- cards
def test_delete_card_hides_it_everywhere(app, deck):
    deck.post("/cards/1/delete", page="/decks/1")
    row = db(app).execute("SELECT deleted_at FROM cards WHERE id = 1").fetchone()
    assert row["deleted_at"] is not None                       # kept in the table
    page = deck.client.get("/decks/1").get_data(as_text=True)
    assert "run" not in page and "eat" in page
    assert deck.client.get("/cards/1/edit").status_code == 404
    assert "run" not in deck.client.get("/decks/1/export/csv").get_data(as_text=True)
    assert "run" not in deck.client.get("/explore/1").get_data(as_text=True)
    assert "run" not in deck.client.get("/decks/1/study").get_data(as_text=True)


def test_deleted_card_is_not_in_counts_stats_and_graph_data(deck):
    deck.post("/decks/1/study/answer", {"card_id": 1, "correct": "0"}, page="/decks")
    assert "run" in deck.client.get("/stats").get_data(as_text=True)     # hardest cards
    deck.post("/cards/1/delete", page="/decks/1")
    assert "run" not in deck.client.get("/stats").get_data(as_text=True)
    assert "Cards: <strong>1</strong>" in deck.client.get("/decks").get_data(as_text=True)


def test_cannot_answer_a_deleted_card(app, deck):
    deck.post("/cards/1/delete", page="/decks/1")
    deck.post("/decks/1/study/answer", {"card_id": 1, "correct": "1"}, page="/decks")
    assert db(app).execute("SELECT COUNT(*) FROM review_log").fetchone()[0] == 0


def test_restore_card(deck):
    deck.post("/cards/1/delete", page="/decks/1")
    r = deck.post("/cards/1/restore", page="/decks/1")
    assert r.status_code == 302
    assert "run" in deck.client.get("/decks/1").get_data(as_text=True)


def test_deleted_front_can_be_reused_and_blocks_restore(deck):
    deck.post("/cards/1/delete", page="/decks/1")
    assert deck.make_card(1, "run", "other").status_code == 302      # allowed now
    r = fetch_post(deck, "/cards/1/restore")
    assert r.status_code == 409 and "same front" in r.get_json()["error"]


def test_restore_card_of_deleted_deck_is_refused(deck):
    deck.post("/cards/1/delete", page="/decks/1")
    deck.post("/decks/1/delete", page="/decks")
    r = fetch_post(deck, "/cards/1/restore")
    assert r.status_code == 409


# ----------------------------------------------------------------- decks
def test_delete_deck_hides_deck_and_cards(app, deck):
    deck.post("/decks/1/delete", page="/decks")
    assert deck.client.get("/decks/1").status_code == 404
    assert "Verbs" not in deck.client.get("/decks").get_data(as_text=True)
    assert deck.client.get("/explore/1").status_code == 404
    assert "Verbs" not in deck.client.get("/explore").get_data(as_text=True)
    assert deck.client.get("/decks/1/export/csv").status_code == 404
    assert deck.client.get("/decks/1/test").status_code == 404
    assert deck.client.get("/stats?deck=1").status_code == 404
    assert deck.client.get("/cards/2/edit").status_code == 404      # card of a hidden deck
    assert db(app).execute("SELECT COUNT(*) FROM cards").fetchone()[0] == 2


def test_restore_deck_brings_cards_back_but_not_earlier_deleted_ones(deck):
    deck.post("/cards/1/delete", page="/decks/1")
    deck.post("/decks/1/delete", page="/decks")
    deck.post("/decks/1/restore", page="/decks")
    page = deck.client.get("/decks/1").get_data(as_text=True)
    assert "eat" in page and "run" not in page
    assert "Verbs" in deck.client.get("/decks").get_data(as_text=True)


def test_restore_is_idempotent(deck):
    assert deck.post("/decks/1/restore", page="/decks").status_code == 302
    assert deck.post("/cards/1/restore", page="/decks").status_code == 302


# ------------------------------------------------------------- responses
def test_json_delete_and_restore(deck):
    r = fetch_post(deck, "/cards/1/delete")
    data = r.get_json()
    assert r.status_code == 200 and data["ok"] and data["restore_url"] == "/cards/1/restore"
    assert data["message"] == "Deleted"
    assert fetch_post(deck, data["restore_url"]).get_json() == {"ok": True}
    assert "run" in deck.client.get("/decks/1").get_data(as_text=True)


def test_normal_delete_shows_undo_toast_once(deck):
    deck.post("/decks/1/delete", page="/decks")
    page = deck.client.get("/decks").get_data(as_text=True)
    assert "toast-undo" in page and "/decks/1/restore" in page
    assert "toast-undo" not in deck.client.get("/decks").get_data(as_text=True)


# --------------------------------------------------------------- security
def test_restore_needs_csrf(deck):
    deck.post("/cards/1/delete", page="/decks/1")
    assert deck.client.post("/cards/1/restore").status_code == 400


def test_other_user_cannot_restore_or_delete(deck):
    deck.post("/cards/1/delete", page="/decks/1")
    deck.post("/decks/1/delete", page="/decks")
    deck.logout()
    deck.register("bob@example.com", "bob", "secret123")
    assert deck.post("/decks/1/restore", page="/decks").status_code == 404
    assert deck.post("/cards/1/restore", page="/decks").status_code == 404


def test_restore_requires_login(client):
    assert client.post("/decks/1/restore").status_code in (302, 400)


# ------------------------------------------------------- purge, migration
def test_purge_removes_only_old_items(app, deck):
    conn = db(app)
    conn.execute("UPDATE cards SET deleted_at = '2000-01-01T00:00:00' WHERE id = 1")
    conn.execute("UPDATE cards SET deleted_at = '2999-01-01T00:00:00' WHERE id = 2")
    conn.commit()
    with app.app_context():
        maintenance.purge_deleted()
    ids = [r[0] for r in db(app).execute("SELECT id FROM cards")]
    assert ids == [2]


def test_old_database_is_migrated_without_losing_data(tmp_path):
    path = tmp_path / "old.sqlite"
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT UNIQUE NOT NULL,
            username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
            daily_goal INTEGER NOT NULL DEFAULT 20, language TEXT NOT NULL DEFAULT 'en',
            created_at TEXT NOT NULL);
        CREATE TABLE decks (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', category TEXT NOT NULL DEFAULT '',
            color TEXT NOT NULL DEFAULT '#8b5cf6', is_public INTEGER NOT NULL DEFAULT 0,
            source_deck_id INTEGER, created_at TEXT NOT NULL);
        CREATE TABLE cards (id INTEGER PRIMARY KEY AUTOINCREMENT, deck_id INTEGER NOT NULL,
            front TEXT NOT NULL, back TEXT NOT NULL, example TEXT NOT NULL DEFAULT '',
            tags TEXT NOT NULL DEFAULT '', image_filename TEXT, box INTEGER NOT NULL DEFAULT 1,
            next_review TEXT NOT NULL, wrong_count INTEGER NOT NULL DEFAULT 0,
            correct_count INTEGER NOT NULL DEFAULT 0, last_reviewed TEXT, created_at TEXT NOT NULL);
        INSERT INTO users (email, username, password_hash, created_at) VALUES ('a@b.co','anna','x','t');
        INSERT INTO decks (user_id, name, created_at) VALUES (1, 'Old deck', 't');
        INSERT INTO cards (deck_id, front, back, next_review, created_at) VALUES (1,'a','b','2000-01-01','t');
    """)
    conn.commit()
    conn.close()
    app = create_app({"TESTING": True, "SECRET_KEY": "k", "DATABASE": str(path),
                      "UPLOAD_FOLDER": str(tmp_path / "up")})
    with app.app_context():
        assert repository.get_deck(1)["name"] == "Old deck"
        assert len(repository.list_cards(1)) == 1
        repository.delete_card(1)
        assert repository.list_cards(1) == []
    create_app({"TESTING": True, "SECRET_KEY": "k", "DATABASE": str(path),
                "UPLOAD_FOLDER": str(tmp_path / "up")})          # second start: nothing breaks
