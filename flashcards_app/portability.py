"""Import and export of decks."""
import sqlite3

from flask import (Blueprint, Response, abort, current_app, flash, g, redirect,
                   render_template, request, url_for)

from . import repository, transfer, validators
from .security import login_required, own_deck_or_404

bp = Blueprint("transfer", __name__)

MIME = {"csv": "text/csv", "json": "application/json", "quizlet": "text/plain"}
EXTENSION = {"csv": "csv", "json": "json", "quizlet": "txt"}


def _download(text: str, fmt: str, name: str) -> Response:
    response = Response(text, mimetype=MIME[fmt] + "; charset=utf-8")
    response.headers["Content-Disposition"] = f'attachment; filename="{name}.{EXTENSION[fmt]}"'
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@bp.route("/decks/<int:deck_id>/export/<fmt>")
@login_required
def export_deck(deck_id, fmt):
    deck = own_deck_or_404(deck_id)
    if fmt not in transfer.EXPORT_FORMATS:
        abort(404)
    cards = list(reversed(repository.list_cards(deck_id)))   # oldest first
    if fmt == "csv":
        text = transfer.to_csv(cards)
    elif fmt == "quizlet":
        text = transfer.to_quizlet(cards)
    else:
        text = transfer.to_json(transfer.deck_dict(deck, cards))
    return _download(text, fmt, transfer.file_slug(deck["name"], f"deck-{deck_id}"))


@bp.route("/export/all.json")
@login_required
def export_all():
    decks = []
    for deck in repository.list_decks_with_counts(g.user["id"]):
        cards = list(reversed(repository.list_cards(deck["id"])))
        decks.append(transfer.deck_dict(deck, cards))
    return _download(transfer.to_json({"decks": decks}), "json", "encoda-backup")


def _read_input() -> str:
    """Text from the uploaded file, or from the text box."""
    upload = request.files.get("file")
    if upload and upload.filename:
        data = upload.stream.read(transfer.MAX_FILE_BYTES + 1)
        return transfer.decode(data)
    pasted = request.form.get("text", "")
    if len(pasted.encode("utf-8")) > transfer.MAX_FILE_BYTES:
        raise transfer.TransferError("err_import_too_big")
    return pasted


def _form_defaults() -> dict:
    return {"target": request.args.get("deck", "new"), "format": "auto", "new_name": "", "text": "",
            "extra_tags": ""}


@bp.route("/import", methods=("GET", "POST"))
@login_required
def import_cards():
    decks = repository.list_decks_with_counts(g.user["id"])
    if request.method == "GET":
        return render_template("transfer/import.html", decks=decks, form=_form_defaults(),
                               errors={}, report=None, formats=transfer.FORMATS)

    form = {"target": request.form.get("target", "new"), "format": request.form.get("format", "auto"),
            "new_name": request.form.get("new_name", "").strip(), "text": request.form.get("text", ""),
            "extra_tags": request.form.get("extra_tags", "").strip()}

    def fail(key, field="general"):
        return render_template("transfer/import.html", decks=decks, form=form,
                               errors={field: key}, report=None, formats=transfer.FORMATS), 400

    try:
        groups = transfer.parse(_read_input(), form["format"])
    except transfer.TransferError as exc:
        return fail(str(exc))

    target = None
    if form["target"] != "new":
        try:
            target = own_deck_or_404(int(form["target"]))
        except ValueError:
            abort(404)
    elif len(form["new_name"]) > validators.MAX_NAME:
        return fail("err_too_long", "new_name")
    if len(form["extra_tags"]) > validators.MAX_TAGS:
        return fail("err_too_long", "extra_tags")
    for group in groups:
        group["cards"] = transfer.add_tags(group["cards"], form["extra_tags"])

    report = {"decks": [], "imported": 0, "skipped": {"invalid": 0, "duplicate": 0, "limit": 0}}
    try:
        if target is not None:
            every_row = [row for group in groups for row in group["cards"]]
            cards, skipped = transfer.clean_cards(every_row, repository.front_set(target["id"]))
            repository.import_cards(target["id"], cards)
            report["decks"].append({"id": target["id"], "name": target["name"], "count": len(cards)})
            _add(report, len(cards), skipped)
        else:
            for position, group in enumerate(groups):
                name = (form["new_name"] if len(groups) == 1 and form["new_name"]
                        else group["name"] or form["new_name"])
                if not name:
                    return fail("err_import_name", "new_name")
                cards, skipped = transfer.clean_cards(group["cards"])
                data = {"name": name[:validators.MAX_NAME],
                        "description": group["description"][:validators.MAX_DESCRIPTION],
                        "category": group["category"][:validators.MAX_CATEGORY],
                        "color": validators.DECK_COLORS[position % len(validators.DECK_COLORS)]}
                deck_id = repository.create_deck_with_cards(g.user["id"], data, cards)
                report["decks"].append({"id": deck_id, "name": data["name"], "count": len(cards)})
                _add(report, len(cards), skipped)
    except sqlite3.Error:
        current_app.logger.exception("Import failed")
        return fail("err_db")

    return render_template("transfer/import.html", decks=repository.list_decks_with_counts(g.user["id"]),
                           form=_form_defaults(), errors={}, report=report, formats=transfer.FORMATS)


def _add(report: dict, count: int, skipped: dict) -> None:
    report["imported"] += count
    for key, value in skipped.items():
        report["skipped"][key] += value
