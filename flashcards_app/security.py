"""Passwords, reset tokens, CSRF protection and the login_required decorator."""
import functools
import hashlib
import hmac
import secrets

from flask import abort, g, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from . import repository


# ------------------------------------------------------------ passwords
def hash_password(password: str) -> str:
    return generate_password_hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    return check_password_hash(password_hash, password)


# --------------------------------------------------------- reset tokens
def hash_token(token: str) -> str:
    """Only the hash of a reset token is stored in the database."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_reset_token() -> tuple:
    """Return (token_for_the_link, hash_for_the_database)."""
    token = secrets.token_urlsafe(32)
    return token, hash_token(token)


# ----------------------------------------------------------------- CSRF
def get_csrf_token() -> str:
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


def _check_csrf() -> None:
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        sent = request.form.get("csrf_token", "") or request.headers.get("X-CSRF-Token", "")
        expected = session.get("csrf", "")
        if not expected or not hmac.compare_digest(sent, expected):
            abort(400)


# ----------------------------------------------------------- login state
def _load_user() -> None:
    g.user = None
    user_id = session.get("user_id")
    if user_id is not None:
        g.user = repository.get_user(user_id)
        if g.user is None:  # account was deleted: drop the stale session
            session.pop("user_id", None)


def login_required(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def own_deck_or_404(deck_id: int):
    """Return the deck if it belongs to the logged-in user, otherwise answer 404."""
    deck = repository.get_deck(deck_id)
    if deck is None or deck["user_id"] != g.user["id"]:
        abort(404)
    return deck


def own_card_or_404(card_id: int):
    card = repository.get_card(card_id)
    if card is None or card["owner_id"] != g.user["id"]:
        abort(404)
    return card


def safe_next(target: str, fallback: str) -> str:
    """Only allow redirects to paths on this site (prevents open redirects)."""
    if target and target.startswith("/") and not target.startswith("//") and "\\" not in target:
        return target
    return fallback


def init_app(app) -> None:
    app.before_request(_load_user)
    app.before_request(_check_csrf)
