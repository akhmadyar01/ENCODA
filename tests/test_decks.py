import io
import sqlite3

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def test_create_edit_delete_deck(user):
    assert user.make_deck("Verbs", description="Common verbs", category="English").status_code == 302
    page = user.client.get("/decks").get_data(as_text=True)
    assert "Verbs" in page and "English" in page

    response = user.post("/decks/1/edit", {"name": "Irregular verbs", "color": "#8b5cf6",
                                           "is_public": "on"}, page="/decks/1/edit")
    assert response.status_code == 302
    page = user.client.get("/decks/1").get_data(as_text=True)
    assert "Irregular verbs" in page and "Public" in page

    assert user.post("/decks/1/delete", page="/decks").status_code == 302
    assert user.client.get("/decks/1").status_code == 404


def test_deck_name_is_required(user):
    page = user.make_deck("").get_data(as_text=True)
    assert "This field is required" in page
    assert "Verbs" not in user.client.get("/decks").get_data(as_text=True)


def test_users_cannot_touch_each_others_decks(h):
    h.register()
    h.make_deck("Private")
    h.make_card(1)
    h.logout()
    h.register("bob@example.com", "bob")
    assert h.client.get("/decks/1").status_code == 404
    assert h.client.get("/decks/1/edit").status_code == 404
    assert h.post("/decks/1/delete", page="/decks").status_code == 404
    assert h.client.get("/cards/1/edit").status_code == 404
    assert h.post("/cards/1/delete", page="/decks").status_code == 404
    assert "Private" not in h.client.get("/decks").get_data(as_text=True)


def test_card_crud(user):
    user.make_deck()
    response = user.make_card(1, "run", "бежать", example="I run daily.", tags="Verbs, verbs, B1")
    assert response.status_code == 302
    page = user.client.get("/decks/1").get_data(as_text=True)
    assert "run" in page and "бежать" in page and "I run daily." in page
    assert "verbs" in page and "b1" in page

    response = user.post("/cards/1/edit", {"front": "walk", "back": "идти"}, page="/cards/1/edit")
    assert response.status_code == 302
    assert "walk" in user.client.get("/decks/1").get_data(as_text=True)

    assert user.post("/cards/1/delete", page="/decks/1").status_code == 302
    assert "This deck has no cards yet." in user.client.get("/decks/1").get_data(as_text=True)


def test_card_needs_front_and_back(user):
    user.make_deck()
    page = user.make_card(1, "", "").get_data(as_text=True)
    assert page.count("This field is required") == 2


def test_duplicate_front_is_rejected_but_editing_itself_is_fine(user):
    user.make_deck()
    user.make_card(1, "run", "бежать")
    page = user.make_card(1, "RUN", "другое").get_data(as_text=True)
    assert "already has a card with the same front" in page
    # saving the same card again must not trigger the duplicate error
    assert user.post("/cards/1/edit", {"front": "run", "back": "бегать"},
                     page="/cards/1/edit").status_code == 302


def test_same_front_allowed_in_different_decks(user):
    user.make_deck("A")
    user.make_deck("B")
    user.make_card(1, "run", "x")
    assert user.make_card(2, "run", "y").status_code == 302


def test_image_upload_replace_remove_and_cleanup(user, app):
    user.make_deck()
    url = "/decks/1/cards/new"
    response = user.post(url, {"front": "cat", "back": "кот",
                               "image": (io.BytesIO(PNG), "cat.png")},
                         page=url, content_type="multipart/form-data")
    assert response.status_code == 302
    folder = app.config["UPLOAD_FOLDER"]
    import os
    files = os.listdir(folder)
    assert len(files) == 1
    assert user.client.get(f"/uploads/{files[0]}").status_code == 200

    # removing the image deletes the file
    user.post("/cards/1/edit", {"front": "cat", "back": "кот", "remove_image": "on"},
              page="/cards/1/edit")
    assert os.listdir(folder) == []


def test_bad_images_are_rejected(user, app):
    user.make_deck()
    url = "/decks/1/cards/new"
    fake = user.post(url, {"front": "a", "back": "b", "image": (io.BytesIO(b"not an image"), "x.png")},
                     page=url, content_type="multipart/form-data")
    assert "Unsupported image" in fake.get_data(as_text=True)
    wrong_ext = user.post(url, {"front": "a", "back": "b", "image": (io.BytesIO(PNG), "x.exe")},
                          page=url, content_type="multipart/form-data")
    assert "Unsupported image" in wrong_ext.get_data(as_text=True)
    big = user.post(url, {"front": "a", "back": "b",
                          "image": (io.BytesIO(PNG + b"0" * (2 * 1024 * 1024)), "x.png")},
                    page=url, content_type="multipart/form-data")
    assert "larger than 2 MB" in big.get_data(as_text=True)
    assert "This deck has no cards yet." in user.client.get("/decks/1").get_data(as_text=True)


def test_upload_route_only_serves_generated_names(user):
    assert user.client.get("/uploads/..%2Fsecret_key.txt").status_code == 404
    assert user.client.get("/uploads/anything.png").status_code == 404


def test_deleting_deck_hides_it_and_keeps_files_until_purge(user, app):
    from flashcards_app import maintenance
    user.make_deck()
    url = "/decks/1/cards/new"
    user.post(url, {"front": "cat", "back": "кот", "image": (io.BytesIO(PNG), "c.png")},
              page=url, content_type="multipart/form-data")
    user.post("/decks/1/delete", page="/decks")
    import os
    assert len(os.listdir(app.config["UPLOAD_FOLDER"])) == 1     # still there: can be restored
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.execute("UPDATE decks SET deleted_at = '2000-01-01T00:00:00'")
    conn.commit()
    with app.app_context():
        assert maintenance.purge_deleted() == 1
    assert os.listdir(app.config["UPLOAD_FOLDER"]) == []
    assert conn.execute("SELECT COUNT(*) FROM cards").fetchone()[0] == 0


def test_card_and_due_counts_on_dashboard(user):
    user.make_deck()
    user.make_card(1, "a", "b")
    user.make_card(1, "c", "d")
    page = user.client.get("/decks").get_data(as_text=True)
    assert "Cards: <strong>2</strong>" in page
    assert "Due today: <strong>2</strong>" in page


def test_html_is_escaped(user):
    user.make_deck("<script>alert(1)</script>")
    page = user.client.get("/decks").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;" in page
