from datetime import date, timedelta

from flashcards_app import progress

TODAY = date(2026, 12, 8)


def d(n):
    return TODAY - timedelta(days=n)


def test_streak_empty():
    assert progress.streaks([], TODAY) == (0, 0)


def test_streak_includes_today():
    assert progress.streaks([d(2), d(1), d(0)], TODAY) == (3, 3)


def test_streak_alive_if_studied_yesterday_only():
    assert progress.streaks([d(2), d(1)], TODAY) == (2, 2)


def test_streak_broken_after_missed_day():
    assert progress.streaks([d(5), d(4), d(3)], TODAY) == (0, 3)


def test_streak_best_is_longest_run_and_duplicates_ignored():
    days = [d(10), d(9), d(8), d(7), d(1), d(1), d(0)]
    assert progress.streaks(days, TODAY) == (2, 4)


def test_fill_days_adds_zero_days():
    rows = [{"review_date": d(1).isoformat(), "total": 4, "correct": 3}]
    days = progress.fill_days(rows, d(2), TODAY)
    assert [x["total"] for x in days] == [0, 4, 0]
    assert days[1]["wrong"] == 1


def test_accuracy():
    assert progress.accuracy(0, 0) is None
    assert progress.accuracy(3, 2) == 67


def test_parse_dates_skips_bad_values():
    assert progress.parse_dates(["2026-12-01", "oops", None]) == [date(2026, 12, 1)]


def test_period_start():
    assert progress.period_start(TODAY, 7) == date(2026, 12, 2)


# ------------------------------------------------------------ routes
def test_stats_requires_login(client):
    assert client.get("/stats").status_code == 302


def test_stats_empty_state(user):
    html = user.client.get("/stats").get_data(as_text=True)
    assert "No answers yet" in html


def test_stats_after_answers(user):
    user.make_deck("Verbs")
    user.make_card(1, "run", "бежать")
    user.post("/decks/1/study/answer", {"card_id": 1, "correct": "1"}, page="/decks")
    html = user.client.get("/stats?days=7").get_data(as_text=True)
    assert "No answers yet" not in html
    assert "100%" in html


def test_stats_invalid_params_fall_back(user):
    assert user.client.get("/stats?days=abc").status_code == 200
    assert user.client.get("/stats?days=5").status_code == 200


def test_stats_other_users_deck_is_404(app, user):
    user.make_deck("Verbs")
    user.logout()
    user.register("bob@example.com", "bob", "secret123")
    assert user.client.get("/stats?deck=1").status_code == 404


def test_stats_page_has_no_image_charts(user):
    user.make_deck("Verbs")
    html = user.client.get("/stats").get_data(as_text=True)
    assert "<img" not in html and "bar-col" in html


def test_stats_follows_language(user):
    user.client.get("/lang/ru")
    assert "Твой прогресс" in user.client.get("/stats").get_data(as_text=True)
    user.client.get("/lang/en")
    assert "Your progress" in user.client.get("/stats").get_data(as_text=True)
