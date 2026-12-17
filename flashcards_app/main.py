"""Landing page and uploaded-image serving."""
from flask import (Blueprint, abort, current_app, g, redirect, render_template,
                   send_from_directory, url_for)

from .uploads import STORED_NAME_RE

bp = Blueprint("main", __name__)


@bp.route("/")
def index():
    if g.user is not None:
        return redirect(url_for("decks.dashboard"))
    return render_template("index.html")


@bp.route("/uploads/<filename>")
def uploaded_file(filename):
    # Only names we generated ourselves (32 hex characters + extension) are served.
    if not STORED_NAME_RE.match(filename):
        abort(404)
    return send_from_directory(current_app.config["UPLOAD_FOLDER"], filename)
