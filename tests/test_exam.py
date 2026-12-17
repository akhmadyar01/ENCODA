import random
from datetime import datetime, timedelta

import pytest

from flashcards_app import exam


def make_cards(n, tags=""):
    return [{"id": i, "front": f"front{i}", "back": f"back{i}", "tags": tags} for i in range(1, n + 1)]


SETTINGS = {"minutes": 15, "count": 6, "types": ["mc", "open", "match"],
            "points": {"mc": 1, "open": 3, "match": 2}}


def test_available_types_depends_on_deck_size():
    assert exam.available_types([]) == []
    assert exam.available_types(make_cards(2)) == ["open"]
    assert exam.available_types(make_cards(4)) == ["open", "mc", "match"]


def test_available_types_needs_distinct_backs():
    cards = make_cards(5)
    for c in cards:
        c["back"] = "same"
    assert exam.available_types(cards) == ["open"]


def test_validate_ok():
    form = {"minutes": "15", "count": "5", "use_mc": "on", "points_mc": "1",
            "use_open": "on", "points_open": "3"}
    settings, errors = exam.validate_settings(form, make_cards(6))
    assert errors == {} and settings["points"] == {"mc": 1.0, "open": 3.0}
    assert settings["types"] == ["mc", "open"]


@pytest.mark.parametrize("field,value,error", [
    ("minutes", "0", "minutes"), ("minutes", "181", "minutes"), ("minutes", "abc", "minutes"),
    ("minutes", "1.5", "minutes"), ("count", "0", "count"), ("count", "51", "count"),
    ("points_mc", "0", "points_mc"), ("points_mc", "-1", "points_mc"),
    ("points_mc", "nan", "points_mc"), ("points_mc", "21", "points_mc")])
def test_validate_rejects_bad_numbers(field, value, error):
    form = {"minutes": "15", "count": "5", "use_mc": "on", "points_mc": "1"}
    form[field] = value
    _, errors = exam.validate_settings(form, make_cards(6))
    assert error in errors


def test_validate_requires_a_type_and_cards():
    _, errors = exam.validate_settings({"minutes": "5", "count": "2"}, make_cards(6))
    assert "types" in errors
    _, errors = exam.validate_settings({"minutes": "5", "count": "2", "use_mc": "on", "points_mc": "1"},
                                       make_cards(2))
    assert errors["types"] == "err_test_type_unavailable"
    _, errors = exam.validate_settings({}, [])
    assert "general" in errors


def test_points_accept_comma_and_round_to_half():
    form = {"minutes": "5", "count": "2", "use_open": "on", "points_open": "2,3"}
    settings, errors = exam.validate_settings(form, make_cards(2))
    assert errors == {} and settings["points"]["open"] == 2.5


def test_build_questions_count_and_total():
    questions = exam.build_questions(make_cards(10), SETTINGS, random.Random(1))
    assert len(questions) == 6
    assert exam.total(questions) == 2 * (1 + 3 + 2)


def test_mc_has_four_distinct_options_including_the_right_one():
    settings = {**SETTINGS, "types": ["mc"], "count": 8}
    for q in exam.build_questions(make_cards(6), settings, random.Random(2)):
        p = q["payload"]
        assert len(p["options"]) == 4 and len(set(p["options"])) == 4
        assert p["options"][p["correct"]] == p["back"]


def test_match_has_four_pairs_and_a_permutation():
    settings = {**SETTINGS, "types": ["match"], "count": 3}
    for q in exam.build_questions(make_cards(5), settings, random.Random(3)):
        p = q["payload"]
        assert len(p["pairs"]) == 4 and sorted(p["order"]) == [0, 1, 2, 3]
        assert len({x["back"] for x in p["pairs"]}) == 4


def test_cards_not_repeated_before_deck_is_used_up():
    settings = {**SETTINGS, "types": ["open"], "count": 6}
    questions = exam.build_questions(make_cards(6), settings, random.Random(4))
    assert len({q["card_id"] for q in questions}) == 6


def test_more_questions_than_cards_still_works():
    settings = {**SETTINGS, "types": ["open"], "count": 20}
    assert len(exam.build_questions(make_cards(3), settings, random.Random(5))) == 20


def question(qtype, **payload):
    return {"qtype": qtype, "points": 2, "payload": payload}


def test_score_mc():
    q = question("mc", options=["a", "b"], correct=1, back="b")
    assert exam.score_question(q, "1") == 2
    assert exam.score_question(q, "0") == 0
    assert exam.score_question(q, "") == 0
    assert exam.score_question(q, None) == 0
    assert exam.score_question(q, "banana") == 0


def test_score_open_partial():
    q = {"qtype": "open", "points": 4, "payload": {"back": "light energy plants"}}
    assert exam.score_question(q, "light energy plants") == 4
    assert 0 < exam.score_question(q, "light") < 4
    assert exam.score_question(q, None) == 0


def test_score_match_partial_credit():
    payload = {"pairs": [{"front": str(i), "back": str(i)} for i in range(4)], "order": [2, 0, 3, 1]}
    q = {"qtype": "match", "points": 4, "payload": payload}
    # left i is correct at slot k where order[k] == i  ->  slots for left 0..3 are 1, 3, 0, 2
    assert exam.score_question(q, ["1", "3", "0", "2"]) == 4
    assert exam.score_question(q, ["1", "3", "", ""]) == 2
    assert exam.score_question(q, ["", "", "", ""]) == 0
    assert exam.score_question(q, ["9", "-1", "x", "2"]) == 1
    assert exam.score_question(q, "garbage") == 0
    assert exam.score_question(q, ["1"]) == 1


def test_status():
    assert exam.status(2, 2) == "correct"
    assert exam.status(1, 2) == "partial"
    assert exam.status(0, 2) == "wrong"


def test_time_helpers():
    start = datetime(2026, 12, 8, 10, 0, 0)
    end = exam.deadline(start, 15)
    assert end == start + timedelta(minutes=15)
    assert exam.seconds_left(end, start + timedelta(minutes=5)) == 600
    assert exam.seconds_left(end, end + timedelta(seconds=30)) == 0
    assert exam.accepts_answers(end, end + timedelta(seconds=5))
    assert not exam.accepts_answers(end, end + timedelta(seconds=11))


def test_review_topics_orders_tags_by_lost_points_and_skips_correct():
    results = [
        {"qtype": "open", "points": 3, "earned": 0, "payload": {"front": "a", "back": "b", "tags": "physics, forces"}},
        {"qtype": "mc", "points": 1, "earned": 0, "payload": {"front": "c", "back": "d", "tags": "forces"}},
        {"qtype": "mc", "points": 1, "earned": 1, "payload": {"front": "e", "back": "f", "tags": "optics"}},
    ]
    topics = exam.review_topics(results)
    assert topics["tags"] == ["forces", "physics"]
    assert topics["cards"] == ["a - b", "c - d"]


def test_verdicts():
    assert exam.verdict_key(9, 10) == "test_verdict_great"
    assert exam.verdict_key(7, 10) == "test_verdict_good"
    assert exam.verdict_key(5, 10) == "test_verdict_ok"
    assert exam.verdict_key(1, 10) == "test_verdict_low"
    assert exam.verdict_key(0, 0) == "test_verdict_low"
