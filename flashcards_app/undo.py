"""Soft delete helpers: answer a delete/restore request either with JSON (when the page's
JavaScript asked for it, so the list can update without reloading) or with a redirect.

After a normal (non-JavaScript) delete the restore link is kept in the session and shown
once as an "Undo" toast on the next page.
"""
from flask import flash, jsonify, redirect, request, session

from .i18n import translate


def wants_json() -> bool:
    return request.headers.get("X-Requested-With") == "fetch"


def deleted(restore_url: str, redirect_to: str):
    if wants_json():
        return jsonify(ok=True, restore_url=restore_url, message=translate("toast_deleted"))
    session["undo"] = {"url": restore_url}
    return redirect(redirect_to)


def restored(redirect_to: str):
    if wants_json():
        return jsonify(ok=True)
    flash("flash_restored", "success")
    return redirect(redirect_to)


def refused(message_key: str, redirect_to: str):
    """The restore cannot be done (for example a duplicate card exists now)."""
    if wants_json():
        return jsonify(ok=False, error=translate(message_key)), 409
    flash(message_key, "error")
    return redirect(redirect_to)


def init_app(app) -> None:
    @app.context_processor
    def _undo_item():
        return {"undo_item": session.pop("undo", None)}
