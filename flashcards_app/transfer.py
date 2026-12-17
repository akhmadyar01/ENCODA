"""Import and export of decks (pure functions: no Flask, no database).

Formats
    csv      header row "front,back,example,tags" (also accepts term/definition),
             or no header: columns are front, back, example, tags. , ; or tab separated.
    quizlet  one card per line, term TAB definition (Quizlet's default export/import format).
             Optional 3rd and 4th columns are the example and the tags. A line that starts
             with # and has no Tab is a section title: its words become the tags of all the
             cards below it, until the next # line ("# drinks", "# fruits", ...).
    json     {"name":..., "cards":[{"front","back","example","tags"}]}, a plain list of
             cards, or {"decks":[...]} (a backup of several decks)

Imported text is untrusted: every card goes through the same validation as the card form,
duplicates and broken rows are skipped (and counted), and the size is limited.
"""
import csv
import io
import json
import re

from . import validators

MAX_CARDS = 1000
MAX_DECKS = 50
MAX_FILE_BYTES = 1_000_000
FORMATS = ("auto", "csv", "json", "quizlet")
EXPORT_FORMATS = ("csv", "json", "quizlet")

_FRONT_NAMES = ("front", "term", "question")
_BACK_NAMES = ("back", "definition", "answer")


class TransferError(ValueError):
    """Raised with a translation key as the message."""


# ------------------------------------------------------------------ reading
def decode(data: bytes) -> str:
    if len(data) > MAX_FILE_BYTES:
        raise TransferError("err_import_too_big")
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise TransferError("err_import_encoding")


def detect_format(text: str) -> str:
    stripped = text.lstrip()
    if stripped[:1] in "{[":
        return "json"
    # Look at the first real line (lines starting with # are section titles, not data).
    for line in stripped.splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            return "quizlet" if "\t" in line else "csv"
    return "quizlet" if stripped.startswith("#") else "csv"


def parse(text: str, fmt: str = "auto") -> list:
    """Return groups: [{"name", "description", "category", "cards": [row, ...]}]."""
    if not text.strip():
        raise TransferError("err_import_empty")
    if fmt not in FORMATS:
        fmt = "auto"
    if fmt == "auto":
        fmt = detect_format(text)
    try:
        if fmt == "json":
            return _parse_json(text)
        rows = _parse_quizlet(text) if fmt == "quizlet" else _parse_csv(text)
    except (csv.Error, ValueError) as exc:
        if isinstance(exc, TransferError):
            raise
        raise TransferError("err_import_format") from exc
    return [{"name": None, "description": "", "category": "", "cards": rows}]


def _unquote_formula(value: str) -> str:
    """Undo the apostrophe added on export to keep spreadsheets from running formulas."""
    if len(value) > 1 and value[0] == "'" and value[1] in "=+@":
        return value[1:]
    return value


def _row(front, back, example="", tags="") -> dict:
    return {"front": _unquote_formula(str(front or "")), "back": _unquote_formula(str(back or "")),
            "example": str(example or ""), "tags": str(tags or "")}


def _parse_quizlet(text: str) -> list:
    rows, section = [], ""
    for line in text.splitlines():
        if not line.strip():
            continue
        if line.lstrip().startswith("#") and "\t" not in line:
            section = line.strip().lstrip("#").strip()     # tags for the cards that follow
            continue
        parts = [p.strip() for p in line.split("\t")] + ["", "", "", ""]
        front, back, example, tags = parts[:4]
        if not rows and front.lower() in _FRONT_NAMES and back.lower() in _BACK_NAMES:
            continue                                        # a header row of a TSV file
        rows.append(_row(front, back, example, ", ".join(t for t in (section, tags) if t)))
    return rows


def _parse_csv(text: str) -> list:
    sample = text[:4000]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    table = [r for r in csv.reader(io.StringIO(text), dialect) if any(c.strip() for c in r)]
    if not table:
        raise TransferError("err_import_empty")

    header = [c.strip().lower() for c in table[0]]
    front_i = next((header.index(n) for n in _FRONT_NAMES if n in header), None)
    back_i = next((header.index(n) for n in _BACK_NAMES if n in header), None)
    if front_i is not None and back_i is not None:
        ex_i = header.index("example") if "example" in header else None
        tag_i = header.index("tags") if "tags" in header else None

        def cell(r, i):
            return r[i] if i is not None and i < len(r) else ""
        return [_row(cell(r, front_i), cell(r, back_i), cell(r, ex_i), cell(r, tag_i))
                for r in table[1:]]
    return [_row(*(r + ["", "", "", ""])[:4]) for r in table]


def _json_card(item) -> dict:
    if isinstance(item, (list, tuple)) and len(item) >= 2:
        return _row(item[0], item[1], *(list(item[2:4])))
    if isinstance(item, dict):
        lowered = {str(k).lower(): v for k, v in item.items()}
        front = next((lowered[n] for n in _FRONT_NAMES if n in lowered), "")
        back = next((lowered[n] for n in _BACK_NAMES if n in lowered), "")
        tags = lowered.get("tags", "")
        if isinstance(tags, list):
            tags = ", ".join(str(t) for t in tags)
        return _row(front, back, lowered.get("example", ""), tags)
    return _row("", "")


def _group(obj: dict) -> dict:
    cards = obj.get("cards")
    if not isinstance(cards, list):
        raise TransferError("err_import_format")
    return {"name": str(obj.get("name") or "").strip() or None,
            "description": str(obj.get("description") or ""),
            "category": str(obj.get("category") or ""),
            "cards": [_json_card(c) for c in cards]}


def _parse_json(text: str) -> list:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise TransferError("err_import_format") from exc
    if isinstance(data, list):
        return [{"name": None, "description": "", "category": "",
                 "cards": [_json_card(c) for c in data]}]
    if isinstance(data, dict) and isinstance(data.get("decks"), list):
        return [_group(d) for d in data["decks"][:MAX_DECKS] if isinstance(d, dict)]
    if isinstance(data, dict):
        return [_group(data)]
    raise TransferError("err_import_format")


# ------------------------------------------------------------------ cleaning
def add_tags(rows, extra: str) -> list:
    """Add the same tags to every row (the "tags for all cards" field of the import page)."""
    extra = extra.strip()
    if not extra:
        return list(rows)
    return [{**row, "tags": ", ".join(t for t in (row["tags"], extra) if t)} for row in rows]


def clean_cards(rows, existing_fronts=()) -> tuple:
    """Validate rows. Returns (cards, skipped) where skipped counts the reasons."""
    seen = {f.lower() for f in existing_fronts}
    cards = []
    skipped = {"invalid": 0, "duplicate": 0, "limit": 0}
    for row in rows:
        data, errors = validators.validate_card(row)
        if errors:
            skipped["invalid"] += 1
        elif data["front"].lower() in seen:
            skipped["duplicate"] += 1
        elif len(cards) >= MAX_CARDS:
            skipped["limit"] += 1
        else:
            seen.add(data["front"].lower())
            cards.append(data)
    return cards, skipped


# ------------------------------------------------------------------ writing
def _safe_cell(value: str) -> str:
    """Spreadsheet programs run text starting with = + @ as a formula; add an apostrophe."""
    return "'" + value if value[:1] in ("=", "+", "@") else value


def to_csv(cards) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["front", "back", "example", "tags"])
    for c in cards:
        writer.writerow([_safe_cell(c["front"]), _safe_cell(c["back"]),
                         _safe_cell(c["example"]), c["tags"]])
    return "﻿" + out.getvalue()   # BOM: Excel then opens Cyrillic and Kazakh correctly


def _one_line(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def to_quizlet(cards) -> str:
    return "\n".join(f"{_one_line(c['front'])}\t{_one_line(c['back'])}" for c in cards) + "\n"


def deck_dict(deck, cards) -> dict:
    return {"name": deck["name"], "description": deck["description"],
            "category": deck["category"],
            "cards": [{"front": c["front"], "back": c["back"], "example": c["example"],
                       "tags": c["tags"]} for c in cards]}


def to_json(data) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2)


def file_slug(name: str, fallback: str) -> str:
    """ASCII-only file name part: 'My deck!' -> 'My-deck'; Cyrillic names use the fallback."""
    slug = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-")[:40]
    return slug or fallback
