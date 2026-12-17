"""The knowledge constellation: a page and the JSON it draws from."""
from flask import Blueprint, g, jsonify, render_template, request

from . import graph, repository
from .security import login_required, own_deck_or_404

bp = Blueprint("constellation", __name__)


def _deck_filter():
    deck_id = request.args.get("deck", type=int)
    if deck_id is not None:
        own_deck_or_404(deck_id)
    return deck_id


@bp.route("/graph")
@login_required
def page():
    deck_id = _deck_filter()
    return render_template("graph.html", decks=repository.list_decks_with_counts(g.user["id"]),
                           deck_id=deck_id)


@bp.route("/graph/data.json")
@login_required
def data():
    deck_id = _deck_filter()
    user_id = g.user["id"]
    rows = repository.list_graph_cards(user_id, deck_id, graph.MAX_CARDS + 1)
    truncated = len(rows) > graph.MAX_CARDS
    decks = [d for d in repository.list_decks_with_counts(user_id)
             if (deck_id is None or d["id"] == deck_id) and d["card_count"] > 0]
    response = jsonify(graph.build_graph(decks, rows[:graph.MAX_CARDS], truncated))
    response.headers["Cache-Control"] = "no-store"
    return response
