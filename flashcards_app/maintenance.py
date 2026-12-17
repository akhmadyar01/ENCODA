"""Housekeeping: permanently remove items that have been in the trash for a week."""
import sqlite3
from datetime import datetime, timedelta

from flask import current_app

from . import repository, uploads

KEEP_DAYS = 7


def purge_deleted(days: int = KEEP_DAYS) -> int:
    """Delete decks and cards trashed more than `days` days ago, and their image files."""
    cutoff = (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")
    try:
        filenames = repository.purge_deleted(cutoff)
    except sqlite3.Error:
        current_app.logger.exception("Could not purge deleted items")
        return 0
    for filename in filenames:
        uploads.delete_image(current_app.config["UPLOAD_FOLDER"], filename)
    return len(filenames)
