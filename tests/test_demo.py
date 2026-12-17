from datetime import date

from flashcards_app import demo, repository


def test_seed_creates_account_decks_cards_and_history(app):
    with app.app_context():
        user_id = demo.seed()
        assert user_id is not None
        decks = repository.list_decks_with_counts(user_id)
        assert len(decks) == 3 and sum(d["card_count"] for d in decks) == 33
        assert repository.review_dates(user_id)          # learning history exists


def test_seed_runs_only_once(app):
    with app.app_context():
        assert demo.seed() is not None
        assert demo.seed() is None
        assert len(repository.list_decks_with_counts(repository.find_user_by_login("demo")["id"])) == 3


def test_demo_user_can_log_in_and_see_statistics(app, client):
    with app.app_context():
        demo.seed()
    from conftest import Helper
    helper = Helper(client)
    r = helper.post("/login", {"login": "demo", "password": "demo12345"})
    assert r.status_code == 302
    html = client.get("/stats").get_data(as_text=True)
    assert "No answers yet" not in html
    assert client.get("/graph/data.json").get_json()["cards"]
    assert "Explore" in client.get("/explore").get_data(as_text=True)


def test_streaks_of_demo_history(app):
    from flashcards_app import progress
    with app.app_context():
        user_id = demo.seed()
        days = progress.parse_dates(repository.review_dates(user_id))
        current, best = progress.streaks(days, date.today())
        assert current >= 1 and best >= current
