import pytest

from flashcards_app import validators as v


@pytest.mark.parametrize("email", ["a@b.co", "anna.k+tag@mail.example.com"])
def test_valid_emails(email):
    assert v.validate_email(email) is None


@pytest.mark.parametrize("email", ["", "no-at-sign", "a@b", "a@@b.com", "a b@c.com", "@x.com"])
def test_invalid_emails(email):
    assert v.validate_email(email) is not None


@pytest.mark.parametrize("name,ok", [
    ("anna", True), ("a_1", True), ("ab", False), ("x" * 21, False),
    ("bad name", False), ("имя", False), ("", False),
])
def test_username_rules(name, ok):
    assert (v.validate_username(name) is None) == ok


@pytest.mark.parametrize("password,error", [
    ("", "err_required"), ("abc12", "err_password_short"),
    ("12345678", "err_password_letter"), ("abcdefgh", "err_password_digit"),
    ("abcdefg1", None), ("пароль123", None),
])
def test_password_rules(password, error):
    assert v.validate_password(password) == error


def test_tags_are_normalised():
    assert v.normalize_tags(" Verbs,verbs , B2,, ") == "verbs, b2"
    assert v.normalize_tags("") == ""


def test_deck_validation_defaults_and_limits():
    clean, errors = v.validate_deck({"name": "  Deck  ", "color": "not-a-colour"})
    assert not errors and clean["name"] == "Deck" and clean["color"] == v.DECK_COLORS[0]
    _, errors = v.validate_deck({"name": ""})
    assert errors["name"] == "err_required"
    _, errors = v.validate_deck({"name": "x" * 61})
    assert errors["name"] == "err_too_long"


def test_card_validation_requires_both_sides():
    _, errors = v.validate_card({"front": "", "back": ""})
    assert errors == {"front": "err_required", "back": "err_required"}
