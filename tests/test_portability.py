import io
import json
import sqlite3

import pytest


@pytest.fixture
def deck(user):
    user.make_deck("Verbs")
    user.make_card(1, "run", "бежать", tags="move")
    user.make_card(1, "eat", "есть")
    return user


def db(app):
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.row_factory = sqlite3.Row
    return conn


def import_text(h, text, **extra):
    data = {"target": "new", "new_name": "Imported", "format": "auto", "text": text, **extra}
    return h.post("/import", data, page="/import")


# ---------------------------------------------------------------- export
def test_export_requires_login(client):
    assert client.get("/decks/1/export/csv").status_code == 302


@pytest.mark.parametrize("fmt,mime", [("csv", "text/csv"), ("json", "application/json"),
                                      ("quizlet", "text/plain")])
def test_export_formats(deck, fmt, mime):
    r = deck.client.get(f"/decks/1/export/{fmt}")
    assert r.status_code == 200 and r.mimetype == mime
    assert "attachment" in r.headers["Content-Disposition"]
    assert "бежать" in r.get_data(as_text=True)


def test_export_unknown_format_and_foreign_deck(deck):
    assert deck.client.get("/decks/1/export/pdf").status_code == 404
    deck.logout()
    deck.register("bob@example.com", "bob", "secret123")
    assert deck.client.get("/decks/1/export/csv").status_code == 404


def test_export_all_is_valid_json(deck):
    data = json.loads(deck.client.get("/export/all.json").get_data(as_text=True))
    assert data["decks"][0]["name"] == "Verbs" and len(data["decks"][0]["cards"]) == 2


# ---------------------------------------------------------------- import
def test_import_page_loads(user):
    assert "Import cards" in user.client.get("/import").get_data(as_text=True)


def test_import_quizlet_into_new_deck(app, user):
    r = import_text(user, "apple\tяблоко\npear\tгруша")
    assert r.status_code == 200 and "2" in r.get_data(as_text=True)
    assert db(app).execute("SELECT COUNT(*) FROM cards").fetchone()[0] == 2
    assert db(app).execute("SELECT name FROM decks").fetchone()[0] == "Imported"


def test_import_into_existing_deck_skips_duplicates(app, deck):
    r = import_text(deck, "run,again\nswim,плавать", target="1")
    html = r.get_data(as_text=True)
    assert "duplicates" in html
    assert db(app).execute("SELECT COUNT(*) FROM cards WHERE deck_id = 1").fetchone()[0] == 3


def test_import_file_upload(app, user):
    data = {"target": "new", "new_name": "FromFile", "format": "csv",
            "file": (io.BytesIO("front,back\nкот,cat\n".encode("utf-8")), "cards.csv"),
            "csrf_token": user.token("/import")}
    r = user.client.post("/import", data=data, content_type="multipart/form-data")
    assert r.status_code == 200
    assert db(app).execute("SELECT front FROM cards").fetchone()[0] == "кот"


def test_import_backup_creates_several_decks(app, deck):
    backup = deck.client.get("/export/all.json").get_data(as_text=True)
    import_text(deck, backup, new_name="")
    names = [r[0] for r in db(app).execute("SELECT name FROM decks ORDER BY id")]
    assert names == ["Verbs", "Verbs"]


@pytest.mark.parametrize("text,key", [("", "nothing to import"), ("{broken", "valid CSV")])
def test_import_errors(user, text, key):
    r = import_text(user, text)
    assert r.status_code == 400 and key in r.get_data(as_text=True)


def test_import_needs_a_name(user):
    r = import_text(user, "a\tb", new_name="")
    assert r.status_code == 400 and "name for the new deck" in r.get_data(as_text=True)


def test_import_into_foreign_deck_is_404(app, deck):
    deck.logout()
    deck.register("bob@example.com", "bob", "secret123")
    assert import_text(deck, "a\tb", target="1").status_code == 404


def test_import_bad_target_is_404(user):
    assert import_text(user, "a\tb", target="abc").status_code == 404


def test_import_too_big(user):
    r = import_text(user, "a" * 1_100_000)
    assert r.status_code == 400 and "too big" in r.get_data(as_text=True)


def test_import_html_is_escaped(app, user):
    import_text(user, "<script>alert(1)</script>\tx")
    html = user.client.get("/decks/1").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html


# ---------------------------------------------------------------- tags on import
def test_import_sections_become_tags(app, user):
    import_text(user, "# drinks\nwater\tвода\ntea\tчай\n# fruits\napple\tяблоко\n")
    rows = db(app).execute("SELECT front, tags FROM cards ORDER BY id").fetchall()
    assert [(r["front"], r["tags"]) for r in rows] == [
        ("water", "drinks"), ("tea", "drinks"), ("apple", "fruits")]


def test_import_tags_for_all_cards_field(app, user):
    import_text(user, "# drinks\nwater\tвода\napple\tяблоко", extra_tags="english, unit 3")
    tags = [r["tags"] for r in db(app).execute("SELECT tags FROM cards ORDER BY id")]
    assert tags == ["drinks, english, unit 3", "drinks, english, unit 3"]   # section applies to both


def test_import_extra_tags_too_long(user):
    r = import_text(user, "a\tb", extra_tags="x" * 101)
    assert r.status_code == 400


def test_imported_tags_appear_in_the_constellation(user):
    import_text(user, "# drinks\nwater\tвода\ntea\tчай\n")
    data = user.client.get("/graph/data.json").get_json()
    assert any(l["type"] == "tag" for l in data["links"])
    assert data["tags"] == [{"tag": "drinks", "count": 2}]
