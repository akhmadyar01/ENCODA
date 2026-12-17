import sqlite3

import pytest


def db(app):
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.row_factory = sqlite3.Row
    return conn


@pytest.fixture
def public_deck(app, user):
    user.make_deck("Chemistry", category="science", is_public="on")
    user.make_card(1, "H2O", "water", tags="basics")
    user.make_card(1, "NaCl", "salt")
    user.make_deck("Secret")          # private deck, id 2
    user.make_card(2, "x", "y")
    return user


def second_user(h):
    h.logout()
    h.register("bob@example.com", "bob", "secret123")


def test_requires_login(client):
    assert client.get("/explore").status_code == 302


def test_lists_only_public_decks(public_deck):
    html = public_deck.client.get("/explore").get_data(as_text=True)
    assert "Chemistry" in html and "Secret" not in html


def test_empty_public_deck_is_hidden(user):
    user.make_deck("Empty", is_public="on")
    assert "Empty" not in user.client.get("/explore").get_data(as_text=True)


def test_search(public_deck):
    assert "Chemistry" in public_deck.client.get("/explore?q=scien").get_data(as_text=True)
    assert "Chemistry" not in public_deck.client.get("/explore?q=zzz").get_data(as_text=True)


@pytest.mark.parametrize("q", ["%", "_", "\\", "'; DROP TABLE decks; --"])
def test_search_special_characters_are_safe(public_deck, q):
    assert public_deck.client.get("/explore", query_string={"q": q}).status_code == 200


def test_other_user_can_view_public_deck(public_deck):
    second_user(public_deck)
    html = public_deck.client.get("/explore/1").get_data(as_text=True)
    assert "water" in html and "Copy to my decks" in html and "by anna" in html


def test_private_deck_is_not_viewable_or_copyable(public_deck):
    second_user(public_deck)
    assert public_deck.client.get("/explore/2").status_code == 404
    assert public_deck.post("/explore/2/copy", {}, page="/explore").status_code == 404


def test_copy_creates_independent_deck(app, public_deck):
    second_user(public_deck)
    r = public_deck.post("/explore/1/copy", {}, page="/explore")
    assert r.status_code == 302
    conn = db(app)
    copy = conn.execute("SELECT * FROM decks WHERE id = 3").fetchone()
    assert copy["user_id"] == 2 and copy["source_deck_id"] == 1 and copy["is_public"] == 0
    cards = conn.execute("SELECT * FROM cards WHERE deck_id = 3").fetchall()
    assert len(cards) == 2 and all(c["box"] == 1 and c["correct_count"] == 0 for c in cards)
    assert "copied" in public_deck.client.get("/explore/1").get_data(as_text=True)


def test_cannot_copy_own_deck(app, public_deck):
    public_deck.post("/explore/1/copy", {}, page="/explore")
    assert db(app).execute("SELECT COUNT(*) FROM decks").fetchone()[0] == 2


def test_owner_sees_own_deck_note(public_deck):
    assert "This is your deck" in public_deck.client.get("/explore/1").get_data(as_text=True)


def test_making_deck_private_hides_it(public_deck):
    public_deck.post("/decks/1/edit", {"name": "Chemistry", "color": "#81d8d0"}, page="/decks/1/edit")
    second_user(public_deck)
    assert public_deck.client.get("/explore/1").status_code == 404


def test_deleting_original_keeps_copy(app, public_deck):
    second_user(public_deck)
    public_deck.post("/explore/1/copy", {}, page="/explore")
    public_deck.logout()
    public_deck.login("anna")
    public_deck.post("/decks/1/delete", {}, page="/decks")
    conn = db(app)
    conn.execute("UPDATE decks SET deleted_at = '2000-01-01T00:00:00' WHERE id = 1")
    conn.commit()
    with app.app_context():
        from flashcards_app import maintenance
        maintenance.purge_deleted()
    row = db(app).execute("SELECT source_deck_id FROM decks WHERE id = 3").fetchone()
    assert row["source_deck_id"] is None
    assert db(app).execute("SELECT COUNT(*) FROM cards WHERE deck_id = 3").fetchone()[0] == 2
