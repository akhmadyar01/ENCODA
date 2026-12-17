import re

import pytest

from flashcards_app import create_app


@pytest.fixture
def app(tmp_path):
    return create_app({
        "TESTING": True,
        "SECRET_KEY": "test-key",
        "DATABASE": str(tmp_path / "test.sqlite"),
        "UPLOAD_FOLDER": str(tmp_path / "uploads"),
    })


@pytest.fixture
def client(app):
    return app.test_client()


class Helper:
    """Small helper that talks to the app the way a browser would (with CSRF tokens)."""

    def __init__(self, client):
        self.client = client

    def token(self, url="/login"):
        html = self.client.get(url).get_data(as_text=True)
        return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)

    def post(self, url, data=None, page="/login", **kwargs):
        data = dict(data or {})
        data["csrf_token"] = self.token(page)
        return self.client.post(url, data=data, **kwargs)

    def register(self, email="anna@example.com", username="anna", password="secret123"):
        return self.post("/register", {
            "email": email, "username": username,
            "password": password, "password2": password}, page="/register")

    def login(self, login="anna", password="secret123"):
        return self.post("/login", {"login": login, "password": password})

    def logout(self):
        return self.post("/logout", page="/decks")

    def make_deck(self, name="Verbs", **extra):
        data = {"name": name, "color": "#81d8d0"}
        data.update(extra)
        return self.post("/decks/new", data, page="/decks/new")

    def make_card(self, deck_id=1, front="run", back="бежать", **extra):
        data = {"front": front, "back": back}
        data.update(extra)
        url = f"/decks/{deck_id}/cards/new"
        return self.post(url, data, page=url)


@pytest.fixture
def h(client):
    return Helper(client)


@pytest.fixture
def user(h):
    """A registered, logged-in user."""
    h.register()
    return h
