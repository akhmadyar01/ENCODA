import pytest

from flashcards_app import answers


@pytest.mark.parametrize("typed,back,expected", [
    ("H2O", "H2O", True),
    ("  h2o  ", "H2O", True),                 # case and spaces ignored
    ("H2O.", "H2O", True),                    # punctuation at the end ignored
    ("бежать", "бежать; бегать", True),       # several accepted answers
    ("бегать", "бежать; бегать", True),
    ("go", "go / walk", True),
    ("go / walk", "go / walk", True),         # the full text is accepted too
    ("  the   cat ", "the cat", True),        # inner spaces are collapsed
    ("ЯБЛОКО", "яблоко", True),
    ("water", "H2O", False),
    ("", "H2O", False),                       # an empty answer is never correct
    ("   ", "H2O", False),
    ("H2", "H2O", False),
])
def test_is_correct(typed, back, expected):
    assert answers.is_correct(typed, back) is expected


def test_accepted_answers_never_contain_empty_string():
    assert "" not in answers.accepted_answers("a;;b/")
