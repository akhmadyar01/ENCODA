"""Registration, login, logout and password reset."""
import sqlite3
from datetime import datetime, timedelta

from flask import (Blueprint, current_app, flash, g, redirect, render_template,
                   request, session, url_for)

from . import repository, security, validators
from .i18n import current_language

bp = Blueprint("auth", __name__)


def _start_session(user) -> None:
    """Log the user in with a fresh session (prevents session fixation)."""
    session.clear()
    session["user_id"] = user["id"]
    session["lang"] = user["language"]


@bp.route("/register", methods=("GET", "POST"))
def register():
    if g.user is not None:
        return redirect(url_for("decks.dashboard"))

    form, errors = {}, {}
    if request.method == "POST":
        form = {
            "email": request.form.get("email", "").strip(),
            "username": request.form.get("username", "").strip(),
        }
        password = request.form.get("password", "")
        password2 = request.form.get("password2", "")

        error = validators.validate_email(form["email"])
        if error:
            errors["email"] = error
        elif repository.email_exists(form["email"]):
            errors["email"] = "err_email_taken"

        error = validators.validate_username(form["username"])
        if error:
            errors["username"] = error
        elif repository.username_exists(form["username"]):
            errors["username"] = "err_username_taken"

        error = validators.validate_password(password)
        if error:
            errors["password"] = error
        elif password != password2:
            errors["password2"] = "err_password_mismatch"

        if not errors:
            try:
                user_id = repository.create_user(
                    form["email"], form["username"],
                    security.hash_password(password), current_language())
            except sqlite3.IntegrityError:  # someone registered the same name a moment ago
                errors["username"] = "err_username_taken"
            except sqlite3.Error:
                current_app.logger.exception("Registration failed")
                flash("err_db", "error")
            else:
                _start_session(repository.get_user(user_id))
                flash("flash_welcome", "success")
                return redirect(url_for("decks.dashboard"))

    return render_template("auth/register.html", form=form, errors=errors)


@bp.route("/login", methods=("GET", "POST"))
def login():
    if g.user is not None:
        return redirect(url_for("decks.dashboard"))

    form, errors = {}, {}
    next_url = request.values.get("next", "")
    if request.method == "POST":
        form = {"login": request.form.get("login", "").strip()}
        password = request.form.get("password", "")

        if not form["login"]:
            errors["login"] = "err_required"
        if not password:
            errors["password"] = "err_required"

        if not errors:
            user = repository.find_user_by_login(form["login"])
            if user is not None and security.verify_password(user["password_hash"], password):
                _start_session(user)
                flash("flash_logged_in", "success")
                return redirect(security.safe_next(next_url, url_for("decks.dashboard")))
            errors["login"] = "err_login_invalid"

    return render_template("auth/login.html", form=form, errors=errors, next_url=next_url)


@bp.route("/logout", methods=("POST",))
def logout():
    lang = session.get("lang")
    session.clear()
    if lang:
        session["lang"] = lang
    flash("flash_logged_out", "success")
    return redirect(url_for("main.index"))


@bp.route("/forgot", methods=("GET", "POST"))
def forgot():
    form, errors, reset_link, submitted = {}, {}, None, False
    if request.method == "POST":
        form = {"email": request.form.get("email", "").strip()}
        error = validators.validate_email(form["email"])
        if error:
            errors["email"] = error
        else:
            submitted = True
            user = repository.find_user_by_email(form["email"])
            if user is not None:
                token, token_hash = security.new_reset_token()
                minutes = current_app.config["RESET_TOKEN_MINUTES"]
                expires = datetime.now() + timedelta(minutes=minutes)
                repository.create_reset(
                    user["id"], token_hash, expires.isoformat(timespec="seconds"))
                # Demo mode: no mail server, so the link is shown on the page.
                reset_link = url_for("auth.reset", token=token)

    return render_template("auth/forgot.html", form=form, errors=errors,
                           reset_link=reset_link, submitted=submitted)


@bp.route("/reset/<token>", methods=("GET", "POST"))
def reset(token):
    row = repository.get_valid_reset(security.hash_token(token))
    if row is None:
        return render_template("auth/reset_invalid.html"), 404

    errors = {}
    if request.method == "POST":
        password = request.form.get("password", "")
        password2 = request.form.get("password2", "")
        error = validators.validate_password(password)
        if error:
            errors["password"] = error
        elif password != password2:
            errors["password2"] = "err_password_mismatch"

        if not errors:
            repository.update_password(row["user_id"], security.hash_password(password))
            repository.finish_resets(row["user_id"])
            flash("flash_password_changed", "success")
            return redirect(url_for("auth.login"))

    return render_template("auth/reset.html", errors=errors, token=token)
