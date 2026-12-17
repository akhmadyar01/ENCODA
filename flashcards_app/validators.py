"""Input validation. Every function returns error *keys* (translated in templates)."""
import re

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}$")
USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,20}$")

DECK_COLORS = ["#8b5cf6", "#81d8d0", "#9fd3f5", "#c4b5fd", "#f5a3c7", "#a7f0c4"]

MAX_NAME = 60
MAX_DESCRIPTION = 300
MAX_CATEGORY = 40
MAX_FRONT = 200
MAX_BACK = 500
MAX_EXAMPLE = 300
MAX_TAGS = 100
MIN_PASSWORD = 8


def validate_email(email: str):
    if not email:
        return "err_required"
    if len(email) > 120 or not EMAIL_RE.match(email):
        return "err_email_invalid"
    return None


def validate_username(username: str):
    if not username:
        return "err_required"
    if not USERNAME_RE.match(username):
        return "err_username_invalid"
    return None


def validate_password(password: str):
    if not password:
        return "err_required"
    if len(password) < MIN_PASSWORD:
        return "err_password_short"
    if not any(ch.isalpha() for ch in password):
        return "err_password_letter"
    if not any(ch.isdigit() for ch in password):
        return "err_password_digit"
    return None


def normalize_tags(raw: str) -> str:
    """'Verbs,  verbs, B2 ' -> 'verbs, b2' (lower-case, no empties, no duplicates)."""
    seen = []
    for part in raw.split(","):
        tag = part.strip().lower()
        if tag and tag not in seen:
            seen.append(tag)
    return ", ".join(seen)


def validate_deck(form) -> tuple:
    """Return (clean_data, errors) for the deck form."""
    errors = {}
    name = form.get("name", "").strip()
    description = form.get("description", "").strip()
    category = form.get("category", "").strip()
    color = form.get("color", DECK_COLORS[0])

    if not name:
        errors["name"] = "err_required"
    elif len(name) > MAX_NAME:
        errors["name"] = "err_too_long"
    if len(description) > MAX_DESCRIPTION:
        errors["description"] = "err_too_long"
    if len(category) > MAX_CATEGORY:
        errors["category"] = "err_too_long"
    if color not in DECK_COLORS:
        color = DECK_COLORS[0]

    clean = {
        "name": name,
        "description": description,
        "category": category,
        "color": color,
        "is_public": 1 if form.get("is_public") else 0,
    }
    return clean, errors


def validate_card(form) -> tuple:
    """Return (clean_data, errors) for the card form (duplicates are checked elsewhere)."""
    errors = {}
    front = form.get("front", "").strip()
    back = form.get("back", "").strip()
    example = form.get("example", "").strip()
    tags = normalize_tags(form.get("tags", ""))

    if not front:
        errors["front"] = "err_required"
    elif len(front) > MAX_FRONT:
        errors["front"] = "err_too_long"
    if not back:
        errors["back"] = "err_required"
    elif len(back) > MAX_BACK:
        errors["back"] = "err_too_long"
    if len(example) > MAX_EXAMPLE:
        errors["example"] = "err_too_long"
    if len(tags) > MAX_TAGS:
        errors["tags"] = "err_too_long"

    return {"front": front, "back": back, "example": example, "tags": tags}, errors
