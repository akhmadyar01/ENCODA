import re


def test_landing_page_and_forms_load(client):
    for url in ("/", "/login", "/register", "/forgot"):
        assert client.get(url).status_code == 200


def test_register_logs_in_and_shows_dashboard(h):
    response = h.register()
    assert response.status_code == 302 and response.headers["Location"].endswith("/decks")
    page = h.client.get("/decks").get_data(as_text=True)
    assert "anna" in page


def test_register_rejects_bad_input(h):
    page = h.post("/register", {"email": "bad", "username": "a", "password": "x",
                                "password2": "y"}, page="/register").get_data(as_text=True)
    assert "Enter a valid email" in page
    assert "3-20 characters" in page
    assert "at least 8 characters" in page


def test_register_password_mismatch(h):
    page = h.post("/register", {"email": "a@b.co", "username": "anna", "password": "secret123",
                                "password2": "secret124"}, page="/register").get_data(as_text=True)
    assert "Passwords do not match" in page


def test_duplicate_email_and_username_are_rejected_case_insensitively(h):
    h.register()
    h.logout()
    page = h.register(email="ANNA@example.com", username="Anna2").get_data(as_text=True)
    assert "already registered" in page
    page = h.register(email="other@example.com", username="ANNA").get_data(as_text=True)
    assert "username is taken" in page


def test_login_by_email_and_by_username(h):
    h.register()
    h.logout()
    assert h.login("anna@example.com").status_code == 302
    h.logout()
    assert h.login("ANNA").status_code == 302


def test_wrong_password_and_unknown_user_give_same_message(h):
    h.register()
    h.logout()
    for login, password in (("anna", "wrong-pass1"), ("nobody", "secret123")):
        page = h.login(login, password).get_data(as_text=True)
        assert "Wrong email/username or password" in page


def test_login_required_redirects_to_login(client):
    response = client.get("/decks")
    assert response.status_code == 302 and "/login?next=/decks" in response.headers["Location"]


def test_login_redirect_ignores_external_next(h):
    h.register()
    h.logout()
    response = h.post("/login", {"login": "anna", "password": "secret123",
                                 "next": "https://evil.example"})
    assert response.headers["Location"].endswith("/decks")


def test_logout_requires_post_and_csrf(h):
    h.register()
    assert h.client.get("/logout").status_code == 405
    assert h.client.post("/logout").status_code == 400  # no CSRF token
    assert h.logout().status_code == 302
    assert h.client.get("/decks").status_code == 302


def test_post_without_csrf_token_is_rejected(client):
    assert client.post("/login", data={"login": "a", "password": "b"}).status_code == 400


def test_password_is_stored_hashed(h, app):
    h.register()
    import sqlite3
    row = sqlite3.connect(app.config["DATABASE"]).execute(
        "SELECT password_hash FROM users").fetchone()
    assert "secret123" not in row[0] and len(row[0]) > 30


def test_forgot_password_full_flow(h):
    h.register()
    h.logout()
    page = h.post("/forgot", {"email": "anna@example.com"}, page="/forgot").get_data(as_text=True)
    link = re.search(r'id="reset-link" href="([^"]+)"', page).group(1)
    assert link.startswith("/reset/")

    assert h.client.get(link).status_code == 200
    page = h.post(link, {"password": "short", "password2": "short"}, page=link).get_data(as_text=True)
    assert "at least 8 characters" in page

    response = h.post(link, {"password": "newpass123", "password2": "newpass123"}, page=link)
    assert response.status_code == 302
    assert h.client.get(link).status_code == 404  # link works only once
    assert h.login("anna", "secret123").status_code == 200  # old password fails
    assert h.login("anna", "newpass123").status_code == 302


def test_forgot_password_unknown_email_shows_no_link(h):
    page = h.post("/forgot", {"email": "ghost@example.com"}, page="/forgot").get_data(as_text=True)
    assert "reset-link" not in page


def test_invalid_reset_token(client):
    assert client.get("/reset/not-a-real-token").status_code == 404
