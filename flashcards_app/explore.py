"""Public decks: browse, look at, and copy to your own account."""
import sqlite3

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template,
                   request, url_for)

from . import repository
from .security import login_required

bp = Blueprint("explore", __name__)

MAX_SHOWN_CARDS = 200
MAX_QUERY = 60


def _public_deck_or_404(deck_id: int):
    deck = repository.get_public_deck(deck_id)
    if deck is None:
        abort(404)
    return deck


@bp.route("/explore")
@login_required
def index():
    query = request.args.get("q", "").strip()[:MAX_QUERY]
    return render_template("explore/index.html", decks=repository.list_public_decks(query),
                           query=query)


@bp.route("/explore/<int:deck_id>")
@login_required
def detail(deck_id):
    deck = _public_deck_or_404(deck_id)
    cards = list(reversed(repository.list_cards(deck_id)))
    return render_template("explore/detail.html", deck=deck, cards=cards[:MAX_SHOWN_CARDS],
                           total=len(cards), mine=deck["user_id"] == g.user["id"])


@bp.route("/explore/<int:deck_id>/copy", methods=("POST",))
@login_required
def copy(deck_id):
    deck = _public_deck_or_404(deck_id)
    if deck["user_id"] == g.user["id"]:
        flash("err_copy_own", "error")
        return redirect(url_for("explore.detail", deck_id=deck_id))
    cards = [{"front": c["front"], "back": c["back"], "example": c["example"], "tags": c["tags"]}
             for c in reversed(repository.list_cards(deck_id))]
    data = {"name": deck["name"], "description": deck["description"],
            "category": deck["category"], "color": deck["color"]}
    try:
        new_id = repository.create_deck_with_cards(g.user["id"], data, cards, source_deck_id=deck_id)
    except sqlite3.Error:
        current_app.logger.exception("Could not copy the deck")
        flash("err_db", "error")
        return redirect(url_for("explore.detail", deck_id=deck_id))
    flash("flash_deck_copied", "success")
    return redirect(url_for("decks.deck_detail", deck_id=new_id))
