import pytest

from flashcards_app import grader


def test_exact_answer_is_full_points():
    assert grader.open_points("бежать", "бежать", 3) == 3


def test_case_and_spaces_ignored():
    assert grader.open_points("  Run  Fast ", "run fast", 3) == 3


def test_alternatives_are_accepted():
    assert grader.open_points("бегать", "бежать; бегать", 3) == 3


def test_small_typo_still_full_points():
    assert grader.open_points("бежат", "бежать", 3) == 3


def test_wrong_answer_is_zero():
    assert grader.open_points("собака", "бежать", 3) == 0


def test_empty_answer_is_zero():
    assert grader.open_points("", "бежать", 3) == 0
    assert grader.open_points("   ", "бежать", 3) == 0


def test_partial_credit_for_half_of_the_words():
    earned = grader.open_points("photosynthesis", "photosynthesis converts light into energy", 4)
    assert 0 < earned < 4


def test_rambling_is_penalised_but_not_zero():
    long = grader.open_points("run fast", "run", 3)
    assert 0 < long < 3


def test_unrelated_similar_looking_word_is_wrong():
    assert grader.open_points("cat", "car", 2) == 0


@pytest.mark.parametrize("typed", ["!!!", "123", "???"])
def test_junk_does_not_crash(typed):
    assert grader.open_points(typed, "word", 2) == 0
