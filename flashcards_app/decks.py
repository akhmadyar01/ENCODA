"""Decks and cards: list, create, edit, delete (only for the owner)."""
import sqlite3

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template,
                   request, url_for)

from . import repository, scheduler, undo, uploads, validators
from .security import login_required, own_card_or_404, own_deck_or_404
from .study import goal_info

bp = Blueprint("decks", __name__)


def _upload_folder() -> str:
    return current_app.config["UPLOAD_FOLDER"]


# ---------------------------------------------------------------- decks
@bp.route("/decks")
@login_required
def dashboard():
    decks = repository.list_decks_with_counts(g.user["id"])
    return render_template("decks/dashboard.html", decks=decks, goal=goal_info())


@bp.route("/decks/new", methods=("GET", "POST"))
@login_required
def deck_new():
    form, errors = {"color": validators.DECK_COLORS[0]}, {}
    if request.method == "POST":
        form, errors = validators.validate_deck(request.form)
        if not errors:
            try:
                deck_id = repository.create_deck(g.user["id"], form)
            except sqlite3.Error:
                current_app.logger.exception("Could not create deck")
                flash("err_db", "error")
            else:
                flash("flash_deck_created", "success")
                return redirect(url_for("decks.deck_detail", deck_id=deck_id))
    return render_template("decks/deck_form.html", form=form, errors=errors,
                           editing=False, colors=validators.DECK_COLORS)


@bp.route("/decks/<int:deck_id>")
@login_required
def deck_detail(deck_id):
    deck = own_deck_or_404(deck_id)
    cards = repository.list_cards(deck_id)
    due_count = len(repository.list_due_cards(deck_id, repository.today()))
    boxes = scheduler.box_stats(repository.box_counts(deck_id))
    return render_template("decks/deck_detail.html", deck=deck, cards=cards,
                           due_count=due_count, boxes=boxes)


@bp.route("/decks/<int:deck_id>/edit", methods=("GET", "POST"))
@login_required
def deck_edit(deck_id):
    deck = own_deck_or_404(deck_id)
    form, errors = dict(deck), {}
    if request.method == "POST":
        form, errors = validators.validate_deck(request.form)
        if not errors:
            try:
                repository.update_deck(deck_id, form)
            except sqlite3.Error:
                current_app.logger.exception("Could not update deck")
                flash("err_db", "error")
            else:
                flash("flash_deck_updated", "success")
                return redirect(url_for("decks.deck_detail", deck_id=deck_id))
    return render_template("decks/deck_form.html", form=form, errors=errors,
                           editing=True, deck=deck, colors=validators.DECK_COLORS)


@bp.route("/decks/<int:deck_id>/delete", methods=("POST",))
@login_required
def deck_delete(deck_id):
    own_deck_or_404(deck_id)
    try:
        repository.delete_deck(deck_id)   # soft delete: the deck can be restored
    except sqlite3.Error:
        current_app.logger.exception("Could not delete deck")
        flash("err_db", "error")
        return redirect(url_for("decks.deck_detail", deck_id=deck_id))
    return undo.deleted(url_for("decks.deck_restore", deck_id=deck_id),
                        url_for("decks.dashboard"))


@bp.route("/decks/<int:deck_id>/restore", methods=("POST",))
@login_required
def deck_restore(deck_id):
    deck = repository.get_deck_including_deleted(deck_id)
    if deck is None or deck["user_id"] != g.user["id"]:
        abort(404)
    try:
        repository.restore_deck(deck_id)
    except sqlite3.Error:
        current_app.logger.exception("Could not restore deck")
        return undo.refused("err_db", url_for("decks.dashboard"))
    return undo.restored(url_for("decks.deck_detail", deck_id=deck_id))


# ---------------------------------------------------------------- cards
def _check_card_form(deck_id: int, exclude_id=None):
    """Validate the text fields of the card form (including the duplicate check)."""
    data, errors = validators.validate_card(request.form)
    if "front" not in errors and repository.card_front_exists(deck_id, data["front"], exclude_id):
        errors["front"] = "err_duplicate_card"
    return data, errors


@bp.route("/decks/<int:deck_id>/cards/new", methods=("GET", "POST"))
@login_required
def card_new(deck_id):
    deck = own_deck_or_404(deck_id)
    form, errors = {}, {}
    if request.method == "POST":
        form, errors = _check_card_form(deck_id)
        image = None
        if not errors:
            image, image_error = uploads.save_image(request.files.get("image"), _upload_folder())
            if image_error:
                errors["image"] = image_error
        if not errors:
            try:
                repository.create_card(deck_id, form, image)
            except sqlite3.Error:
                current_app.logger.exception("Could not create card")
                uploads.delete_image(_upload_folder(), image)
                flash("err_db", "error")
            else:
                flash("flash_card_created", "success")
                return redirect(url_for("decks.deck_detail", deck_id=deck_id))
    return render_template("decks/card_form.html", form=form, errors=errors,
                           editing=False, deck=deck, card=None)


@bp.route("/cards/<int:card_id>/edit", methods=("GET", "POST"))
@login_required
def card_edit(card_id):
    card = own_card_or_404(card_id)
    deck = repository.get_deck(card["deck_id"])
    form, errors = dict(card), {}
    if request.method == "POST":
        form, errors = _check_card_form(card["deck_id"], exclude_id=card_id)
        new_image, image_error = None, None
        if not errors:
            new_image, image_error = uploads.save_image(
                request.files.get("image"), _upload_folder())
            if image_error:
                errors["image"] = image_error
        if not errors:
            # Keep the old image unless a new one was uploaded or "remove" was ticked.
            keep = card["image_filename"]
            if new_image:
                keep = new_image
            elif request.form.get("remove_image"):
                keep = None
            try:
                repository.update_card(card_id, form, keep)
            except sqlite3.Error:
                current_app.logger.exception("Could not update card")
                uploads.delete_image(_upload_folder(), new_image)
                flash("err_db", "error")
            else:
                if keep != card["image_filename"]:
                    uploads.delete_image(_upload_folder(), card["image_filename"])
                flash("flash_card_updated", "success")
                return redirect(url_for("decks.deck_detail", deck_id=card["deck_id"]))
    return render_template("decks/card_form.html", form=form, errors=errors,
                           editing=True, deck=deck, card=card)


@bp.route("/cards/<int:card_id>/delete", methods=("POST",))
@login_required
def card_delete(card_id):
    card = own_card_or_404(card_id)
    try:
        repository.delete_card(card_id)   # soft delete: the image file stays until purged
    except sqlite3.Error:
        current_app.logger.exception("Could not delete card")
        flash("err_db", "error")
        return redirect(url_for("decks.deck_detail", deck_id=card["deck_id"]))
    return undo.deleted(url_for("decks.card_restore", card_id=card_id),
                        url_for("decks.deck_detail", deck_id=card["deck_id"]))


@bp.route("/cards/<int:card_id>/restore", methods=("POST",))
@login_required
def card_restore(card_id):
    card = repository.get_card_including_deleted(card_id)
    if card is None or card["owner_id"] != g.user["id"]:
        abort(404)
    if card["deck_deleted"]:
        return undo.refused("err_restore_deck_deleted", url_for("decks.dashboard"))
    back_to = url_for("decks.deck_detail", deck_id=card["deck_id"])
    if card["deleted_at"] is None:
        return undo.restored(back_to)
    if repository.card_front_exists(card["deck_id"], card["front"], card_id):
        return undo.refused("err_restore_duplicate", back_to)
    try:
        repository.restore_card(card_id)
    except sqlite3.Error:
        current_app.logger.exception("Could not restore card")
        return undo.refused("err_db", back_to)
    return undo.restored(back_to)
