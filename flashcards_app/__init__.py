"""Application factory for the ENCODA website."""
import os
import secrets
import sqlite3
from pathlib import Path

from flask import Flask, render_template

from . import (auth, constellation, db, decks, exams, explore, i18n, main, maintenance,
               portability, security, speech, stats, study, undo)


def _load_secret_key(instance_path: str) -> str:
    """Use $SECRET_KEY if set, otherwise create a key once and keep it in instance/."""
    from_env = os.environ.get("SECRET_KEY")
    if from_env:
        return from_env
    key_file = Path(instance_path) / "secret_key.txt"
    if key_file.exists():
        saved = key_file.read_text(encoding="utf-8").strip()
        if saved:  # an empty file is ignored and replaced
            return saved
    key = secrets.token_hex(32)
    key_file.write_text(key, encoding="utf-8")
    return key


def _error_page(status: int, title_key: str, text_key: str):
    return render_template("error.html", title_key=title_key, text_key=text_key), status


def create_app(test_config=None, instance_path=None) -> Flask:
    app = Flask(__name__, instance_path=instance_path, instance_relative_config=True)
    os.makedirs(app.instance_path, exist_ok=True)

    app.config.update(
        DATABASE=os.path.join(app.instance_path, "flashcards.sqlite"),
        UPLOAD_FOLDER=os.path.join(app.instance_path, "uploads"),
        MAX_CONTENT_LENGTH=3 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        RESET_TOKEN_MINUTES=30,
    )
    if test_config:
        app.config.update(test_config)
    # Flask already defines SECRET_KEY as None, so setdefault() would not work here.
    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = _load_secret_key(app.instance_path)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    db.init_app(app)
    security.init_app(app)
    i18n.init_app(app)
    undo.init_app(app)
    app.add_template_global(speech.detect_lang, "speech_lang")
    app.register_blueprint(main.bp)
    app.register_blueprint(auth.bp)
    app.register_blueprint(decks.bp)
    app.register_blueprint(study.bp)
    app.register_blueprint(stats.bp)
    app.register_blueprint(exams.bp)
    app.register_blueprint(portability.bp)
    app.register_blueprint(explore.bp)
    app.register_blueprint(constellation.bp)

    with app.app_context():
        maintenance.purge_deleted()

    @app.errorhandler(400)
    def bad_request(_error):
        return _error_page(400, "err_500_title", "err_csrf")

    @app.errorhandler(404)
    def not_found(_error):
        return _error_page(404, "err_404_title", "err_404_text")

    @app.errorhandler(413)
    def too_large(_error):
        return _error_page(413, "err_500_title", "err_413")

    @app.errorhandler(sqlite3.Error)
    def database_error(error):
        app.logger.exception("Database error: %s", error)
        return _error_page(500, "err_500_title", "err_db")

    return app
