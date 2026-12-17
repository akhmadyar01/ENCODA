import re
from pathlib import Path

from flashcards_app.translations import EN, KK, RU

TEMPLATES = Path(__file__).resolve().parent.parent / "flashcards_app" / "templates"


def test_all_languages_have_the_same_keys():
    assert set(EN) == set(RU) == set(KK)


def test_no_empty_translations():
    for table in (EN, RU, KK):
        assert all(text.strip() for text in table.values())


def test_every_key_used_in_templates_and_code_exists():
    used = set()
    for path in TEMPLATES.rglob("*.html"):
        used |= set(re.findall(r"(?<![\w.])t\('([a-z0-9_]+)'\)", path.read_text(encoding="utf-8")))
        # keys passed as strings to macros / title_key variables
        used |= set(re.findall(r"'((?:field|hint|btn)_[a-z0-9_]+|(?:deck|card)_(?:new|edit)_title)'",
                               path.read_text(encoding="utf-8")))
    code = "".join(p.read_text(encoding="utf-8")
                   for p in (TEMPLATES.parent).glob("*.py") if p.name != "translations.py")
    used |= set(re.findall(r'"((?:err|flash)_[a-z0-9_]+)"', code))
    missing = sorted(key for key in used if key not in EN)
    assert not missing, f"keys missing from translations: {missing}"


def test_language_switch_changes_page(client):
    assert "Log in" in client.get("/login").get_data(as_text=True)
    client.get("/lang/ru")
    assert "Войти" in client.get("/login").get_data(as_text=True)
    client.get("/lang/kk")
    assert "Кіру" in client.get("/login").get_data(as_text=True)


def test_unknown_language_is_ignored_and_redirect_is_safe(client):
    response = client.get("/lang/xx?next=//evil.example")
    assert response.status_code == 302
    assert response.headers["Location"] == "/"
