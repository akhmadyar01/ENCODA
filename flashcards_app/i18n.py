"""Interface language (English / Russian / Kazakh)."""
from flask import Blueprint, g, redirect, request, session

from . import repository
from .security import get_csrf_token, safe_next
from .translations import TRANSLATIONS

LANGUAGES = {"en": "EN", "ru": "RU", "kk": "ҚАЗ"}
DEFAULT_LANGUAGE = "en"

bp = Blueprint("i18n", __name__)


def current_language() -> str:
    lang = session.get("lang")
    return lang if lang in LANGUAGES else DEFAULT_LANGUAGE


def translate(key: str) -> str:
    """Look the key up in the current language, then in English, then return the key."""
    table = TRANSLATIONS.get(current_language(), {})
    return table.get(key) or TRANSLATIONS[DEFAULT_LANGUAGE].get(key, key)


@bp.route("/lang/<code>")
def switch(code):
    if code in LANGUAGES:
        session["lang"] = code
        if g.user is not None:
            repository.set_language(g.user["id"], code)
    return redirect(safe_next(request.args.get("next", ""), "/"))


def _inject() -> dict:
    return {
        "t": translate,
        "lang": current_language(),
        "languages": LANGUAGES,
        "csrf_token": get_csrf_token,
        "current_user": g.get("user"),
    }


def init_app(app) -> None:
    app.register_blueprint(bp)
    app.context_processor(_inject)
