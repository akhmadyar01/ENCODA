"""Saving and deleting card images safely."""
import logging
import os
import re
import secrets

MAX_IMAGE_BYTES = 2 * 1024 * 1024
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
STORED_NAME_RE = re.compile(r"^[0-9a-f]{32}\.(png|jpg|gif|webp)$")

log = logging.getLogger(__name__)


def _looks_like_image(extension: str, data: bytes) -> bool:
    """Check the file header, because the extension alone can be faked."""
    if extension == "png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if extension in ("jpg", "jpeg"):
        return data.startswith(b"\xff\xd8\xff")
    if extension == "gif":
        return data.startswith((b"GIF87a", b"GIF89a"))
    if extension == "webp":
        return data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    return False


def save_image(file_storage, folder: str) -> tuple:
    """Return (stored_filename, error_key). (None, None) means no file was sent."""
    if file_storage is None or not file_storage.filename:
        return None, None

    name = file_storage.filename
    extension = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if extension not in ALLOWED_EXTENSIONS:
        return None, "err_image_type"

    data = file_storage.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        return None, "err_image_size"
    if not _looks_like_image(extension, data):
        return None, "err_image_type"

    stored = f"{secrets.token_hex(16)}.{'jpg' if extension == 'jpeg' else extension}"
    try:
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, stored), "wb") as handle:
            handle.write(data)
    except OSError:
        log.exception("Could not save uploaded image")
        return None, "err_image_save"
    return stored, None


def delete_image(folder: str, filename) -> None:
    """Remove an image file; a missing file is not an error."""
    if not filename or not STORED_NAME_RE.match(filename):
        return
    try:
        os.remove(os.path.join(folder, filename))
    except FileNotFoundError:
        pass
    except OSError:
        log.exception("Could not delete image %s", filename)
