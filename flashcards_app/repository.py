"""All SQL lives here. Routes never write queries themselves."""
from datetime import date, datetime

from .db import get_db


def today() -> str:
    return date.today().isoformat()


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


# ---------------------------------------------------------------- users
def create_user(email: str, username: str, password_hash: str, language: str) -> int:
    cur = get_db().execute(
        "INSERT INTO users (email, username, password_hash, language, created_at)"
        " VALUES (?, ?, ?, ?, ?)",
        (email, username, password_hash, language, now()),
    )
    get_db().commit()
    return cur.lastrowid


def get_user(user_id: int):
    return get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def find_user_by_login(login: str):
    """Find a user by email OR username (both are case-insensitive)."""
    return get_db().execute(
        "SELECT * FROM users WHERE email = ? OR username = ?", (login, login)
    ).fetchone()


def find_user_by_email(email: str):
    return get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()


def email_exists(email: str) -> bool:
    return find_user_by_email(email) is not None


def username_exists(username: str) -> bool:
    row = get_db().execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone()
    return row is not None


def update_password(user_id: int, password_hash: str) -> None:
    get_db().execute("UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, user_id))
    get_db().commit()


def set_language(user_id: int, language: str) -> None:
    get_db().execute("UPDATE users SET language = ? WHERE id = ?", (language, user_id))
    get_db().commit()


# ------------------------------------------------------ password resets
def create_reset(user_id: int, token_hash: str, expires_at: str) -> None:
    get_db().execute(
        "INSERT INTO password_resets (user_id, token_hash, expires_at) VALUES (?, ?, ?)",
        (user_id, token_hash, expires_at),
    )
    get_db().commit()


def get_valid_reset(token_hash: str):
    return get_db().execute(
        "SELECT * FROM password_resets WHERE token_hash = ? AND used = 0 AND expires_at > ?",
        (token_hash, now()),
    ).fetchone()


def finish_resets(user_id: int) -> None:
    """Mark every reset link of this user as used."""
    get_db().execute("UPDATE password_resets SET used = 1 WHERE user_id = ?", (user_id,))
    get_db().commit()


# ---------------------------------------------------------------- decks
def list_decks_with_counts(user_id: int):
    return get_db().execute(
        "SELECT d.*, COUNT(c.id) AS card_count,"
        "       COALESCE(SUM(CASE WHEN c.next_review <= ? THEN 1 ELSE 0 END), 0) AS due_count"
        " FROM decks d LEFT JOIN cards c ON c.deck_id = d.id AND c.deleted_at IS NULL"
        " WHERE d.user_id = ? AND d.deleted_at IS NULL GROUP BY d.id ORDER BY d.id DESC",
        (today(), user_id),
    ).fetchall()


def get_deck(deck_id: int):
    """A deck that has not been deleted (a soft-deleted deck is treated as missing)."""
    return get_db().execute(
        "SELECT * FROM decks WHERE id = ? AND deleted_at IS NULL", (deck_id,)).fetchone()


def get_deck_including_deleted(deck_id: int):
    """Used only to restore a deck: finds it even when it is in the trash."""
    return get_db().execute("SELECT * FROM decks WHERE id = ?", (deck_id,)).fetchone()


def create_deck(user_id: int, data: dict) -> int:
    cur = get_db().execute(
        "INSERT INTO decks (user_id, name, description, category, color, is_public, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (user_id, data["name"], data["description"], data["category"],
         data["color"], data["is_public"], now()),
    )
    get_db().commit()
    return cur.lastrowid


def update_deck(deck_id: int, data: dict) -> None:
    get_db().execute(
        "UPDATE decks SET name = ?, description = ?, category = ?, color = ?, is_public = ?"
        " WHERE id = ?",
        (data["name"], data["description"], data["category"],
         data["color"], data["is_public"], deck_id),
    )
    get_db().commit()


def delete_deck(deck_id: int) -> None:
    """Soft delete: the deck (and, through it, its cards) is hidden but can be restored."""
    get_db().execute(
        "UPDATE decks SET deleted_at = ? WHERE id = ? AND deleted_at IS NULL", (now(), deck_id))
    get_db().commit()


def restore_deck(deck_id: int) -> None:
    get_db().execute("UPDATE decks SET deleted_at = NULL WHERE id = ?", (deck_id,))
    get_db().commit()


# ---------------------------------------------------------------- cards
def list_cards(deck_id: int):
    return get_db().execute(
        "SELECT * FROM cards WHERE deck_id = ? AND deleted_at IS NULL ORDER BY id DESC",
        (deck_id,)
    ).fetchall()


def get_card(card_id: int):
    """A card that is not deleted, in a deck that is not deleted, plus the id of the
    user who owns the deck (owner_id)."""
    return get_db().execute(
        "SELECT c.*, d.user_id AS owner_id FROM cards c"
        " JOIN decks d ON d.id = c.deck_id"
        " WHERE c.id = ? AND c.deleted_at IS NULL AND d.deleted_at IS NULL",
        (card_id,),
    ).fetchone()


def get_card_including_deleted(card_id: int):
    """Used only to restore a card. deck_deleted tells whether its deck is in the trash."""
    return get_db().execute(
        "SELECT c.*, d.user_id AS owner_id, (d.deleted_at IS NOT NULL) AS deck_deleted"
        " FROM cards c JOIN decks d ON d.id = c.deck_id WHERE c.id = ?",
        (card_id,),
    ).fetchone()


def card_front_exists(deck_id: int, front: str, exclude_id=None) -> bool:
    row = get_db().execute(
        "SELECT 1 FROM cards WHERE deck_id = ? AND lower(front) = lower(?) AND id != ?"
        " AND deleted_at IS NULL",
        (deck_id, front, exclude_id or 0),
    ).fetchone()
    return row is not None


def create_card(deck_id: int, data: dict, image_filename) -> int:
    cur = get_db().execute(
        "INSERT INTO cards (deck_id, front, back, example, tags, image_filename,"
        " box, next_review, created_at) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)",
        (deck_id, data["front"], data["back"], data["example"], data["tags"],
         image_filename, today(), now()),
    )
    get_db().commit()
    return cur.lastrowid


def update_card(card_id: int, data: dict, image_filename) -> None:
    get_db().execute(
        "UPDATE cards SET front = ?, back = ?, example = ?, tags = ?, image_filename = ?"
        " WHERE id = ?",
        (data["front"], data["back"], data["example"], data["tags"], image_filename, card_id),
    )
    get_db().commit()


def delete_card(card_id: int) -> None:
    """Soft delete: hidden everywhere, but can be restored."""
    get_db().execute(
        "UPDATE cards SET deleted_at = ? WHERE id = ? AND deleted_at IS NULL", (now(), card_id))
    get_db().commit()


def restore_card(card_id: int) -> None:
    get_db().execute("UPDATE cards SET deleted_at = NULL WHERE id = ?", (card_id,))
    get_db().commit()


# ---------------------------------------------------------------- studying
def list_due_cards(deck_id: int, on_date: str):
    return get_db().execute(
        "SELECT id, front, back, example, image_filename, box, next_review, wrong_count"
        " FROM cards WHERE deck_id = ? AND next_review <= ? AND deleted_at IS NULL",
        (deck_id, on_date),
    ).fetchall()


def count_cards(deck_id: int) -> int:
    return get_db().execute(
        "SELECT COUNT(*) FROM cards WHERE deck_id = ? AND deleted_at IS NULL",
        (deck_id,)).fetchone()[0]


def next_due_date(deck_id: int, after_date: str):
    """The earliest review date after `after_date`, or None."""
    row = get_db().execute(
        "SELECT MIN(next_review) FROM cards WHERE deck_id = ? AND next_review > ?"
        " AND deleted_at IS NULL",
        (deck_id, after_date),
    ).fetchone()
    return row[0]


def box_counts(deck_id: int) -> dict:
    rows = get_db().execute(
        "SELECT box, COUNT(*) AS n FROM cards WHERE deck_id = ? AND deleted_at IS NULL"
        " GROUP BY box", (deck_id,)
    ).fetchall()
    return {row["box"]: row["n"] for row in rows}


def apply_review(card_id: int, user_id: int, deck_id: int, correct: bool, mode: str,
                 box_before: int, box_after: int, next_review: str) -> None:
    """Update the card and write the log row in ONE transaction."""
    conn = get_db()
    with conn:
        conn.execute(
            "UPDATE cards SET box = ?, next_review = ?, last_reviewed = ?,"
            " correct_count = correct_count + ?, wrong_count = wrong_count + ?"
            " WHERE id = ?",
            (box_after, next_review, now(), int(correct), int(not correct), card_id),
        )
        conn.execute(
            "INSERT INTO review_log (user_id, deck_id, card_id, review_date, reviewed_at,"
            " correct, mode, box_before, box_after) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (user_id, deck_id, card_id, today(), now(), int(correct), mode,
             box_before, box_after),
        )


def count_reviews_on(user_id: int, on_date: str) -> int:
    return get_db().execute(
        "SELECT COUNT(*) FROM review_log WHERE user_id = ? AND review_date = ?",
        (user_id, on_date),
    ).fetchone()[0]


def set_daily_goal(user_id: int, goal: int) -> None:
    get_db().execute("UPDATE users SET daily_goal = ? WHERE id = ?", (goal, user_id))
    get_db().commit()


# -------------------------------------------------------------- statistics
def _deck_filter(deck_id, column: str) -> tuple:
    """Optional 'AND <column> = ?' part of a query."""
    if deck_id is None:
        return "", ()
    return f" AND {column} = ?", (deck_id,)


def daily_review_stats(user_id: int, since: str, deck_id=None):
    extra, params = _deck_filter(deck_id, "deck_id")
    return get_db().execute(
        "SELECT review_date, COUNT(*) AS total, SUM(correct) AS correct FROM review_log"
        " WHERE user_id = ? AND review_date >= ?" + extra +
        " GROUP BY review_date ORDER BY review_date",
        (user_id, since, *params),
    ).fetchall()


def review_dates(user_id: int, deck_id=None) -> list:
    """Every date on which the user answered at least one card."""
    extra, params = _deck_filter(deck_id, "deck_id")
    rows = get_db().execute(
        "SELECT DISTINCT review_date FROM review_log WHERE user_id = ?" + extra +
        " ORDER BY review_date",
        (user_id, *params),
    ).fetchall()
    return [row["review_date"] for row in rows]


def user_box_counts(user_id: int, deck_id=None) -> dict:
    extra, params = _deck_filter(deck_id, "d.id")
    rows = get_db().execute(
        "SELECT c.box, COUNT(*) AS n FROM cards c JOIN decks d ON d.id = c.deck_id"
        " WHERE d.user_id = ? AND c.deleted_at IS NULL AND d.deleted_at IS NULL" + extra +
        " GROUP BY c.box",
        (user_id, *params),
    ).fetchall()
    return {row["box"]: row["n"] for row in rows}


def hardest_cards(user_id: int, deck_id=None, limit: int = 5):
    extra, params = _deck_filter(deck_id, "d.id")
    return get_db().execute(
        "SELECT c.id, c.front, c.back, c.wrong_count, d.id AS deck_id, d.name AS deck_name"
        " FROM cards c JOIN decks d ON d.id = c.deck_id"
        " WHERE d.user_id = ? AND c.wrong_count > 0 AND c.deleted_at IS NULL"
        " AND d.deleted_at IS NULL" + extra +
        " ORDER BY c.wrong_count DESC, c.id LIMIT ?",
        (user_id, *params, limit),
    ).fetchall()


# ------------------------------------------------------------------- tests
def create_exam(user_id: int, deck, minutes: int, started: str, deadline: str,
                questions: list, max_score: float) -> int:
    """Save a new test and its questions in one transaction."""
    import json
    conn = get_db()
    with conn:
        cur = conn.execute(
            "INSERT INTO exams (user_id, deck_id, deck_name, started_at, deadline_at,"
            " duration_minutes, max_score) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, deck["id"], deck["name"], started, deadline, minutes, max_score))
        exam_id = cur.lastrowid
        conn.executemany(
            "INSERT INTO exam_questions (exam_id, position, card_id, qtype, points, payload)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            [(exam_id, i, q["card_id"], q["qtype"], q["points"],
              json.dumps(q["payload"], ensure_ascii=False)) for i, q in enumerate(questions)])
    return exam_id


def get_exam(exam_id: int):
    return get_db().execute("SELECT * FROM exams WHERE id = ?", (exam_id,)).fetchone()


def list_exam_questions(exam_id: int) -> list:
    import json
    rows = get_db().execute(
        "SELECT * FROM exam_questions WHERE exam_id = ? ORDER BY position", (exam_id,)).fetchall()
    questions = []
    for row in rows:
        item = dict(row)
        item["payload"] = json.loads(row["payload"])
        item["answer"] = json.loads(row["answer"]) if row["answer"] is not None else None
        questions.append(item)
    return questions


def finish_exam(exam_id: int, results: list, score: float, finished: str) -> bool:
    """Store answers and points. Only works once: a finished test is never changed."""
    import json
    conn = get_db()
    with conn:
        cur = conn.execute(
            "UPDATE exams SET finished_at = ?, score = ? WHERE id = ? AND finished_at IS NULL",
            (finished, score, exam_id))
        if cur.rowcount == 0:
            return False
        conn.executemany(
            "UPDATE exam_questions SET answer = ?, earned = ? WHERE id = ?",
            [(json.dumps(r["answer"], ensure_ascii=False), r["earned"], r["id"]) for r in results])
    return True


def list_exams(user_id: int, deck_id: int, limit: int = 5):
    return get_db().execute(
        "SELECT * FROM exams WHERE user_id = ? AND deck_id = ? AND finished_at IS NOT NULL"
        " ORDER BY id DESC LIMIT ?", (user_id, deck_id, limit)).fetchall()


# ------------------------------------------------- import / public decks
def front_set(deck_id: int) -> set:
    rows = get_db().execute(
        "SELECT front FROM cards WHERE deck_id = ? AND deleted_at IS NULL", (deck_id,)).fetchall()
    return {row["front"].lower() for row in rows}


def import_cards(deck_id: int, cards: list) -> int:
    """Insert many cards in one transaction (all or nothing)."""
    conn = get_db()
    with conn:
        conn.executemany(
            "INSERT INTO cards (deck_id, front, back, example, tags, box, next_review, created_at)"
            " VALUES (?, ?, ?, ?, ?, 1, ?, ?)",
            [(deck_id, c["front"], c["back"], c["example"], c["tags"], today(), now())
             for c in cards])
    return len(cards)


def create_deck_with_cards(user_id: int, data: dict, cards: list, source_deck_id=None) -> int:
    conn = get_db()
    with conn:
        cur = conn.execute(
            "INSERT INTO decks (user_id, name, description, category, color, is_public,"
            " source_deck_id, created_at) VALUES (?, ?, ?, ?, ?, 0, ?, ?)",
            (user_id, data["name"], data["description"], data["category"], data["color"],
             source_deck_id, now()))
        deck_id = cur.lastrowid
        conn.executemany(
            "INSERT INTO cards (deck_id, front, back, example, tags, box, next_review, created_at)"
            " VALUES (?, ?, ?, ?, ?, 1, ?, ?)",
            [(deck_id, c["front"], c["back"], c["example"], c["tags"], today(), now())
             for c in cards])
    return deck_id


def list_public_decks(query: str = "", limit: int = 60):
    sql = ("SELECT d.*, u.username,"
           " (SELECT COUNT(*) FROM cards c WHERE c.deck_id = d.id AND c.deleted_at IS NULL)"
           "   AS card_count,"
           " (SELECT COUNT(*) FROM decks x WHERE x.source_deck_id = d.id"
           "   AND x.deleted_at IS NULL) AS copies"
           " FROM decks d JOIN users u ON u.id = d.user_id"
           " WHERE d.is_public = 1 AND d.deleted_at IS NULL"
           " AND EXISTS (SELECT 1 FROM cards c WHERE c.deck_id = d.id AND c.deleted_at IS NULL)")
    params = []
    if query:
        like = "%" + query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        sql += (" AND (d.name LIKE ? ESCAPE '\\' OR d.category LIKE ? ESCAPE '\\'"
                " OR d.description LIKE ? ESCAPE '\\')")
        params += [like, like, like]
    sql += " ORDER BY copies DESC, d.id DESC LIMIT ?"
    return get_db().execute(sql, (*params, limit)).fetchall()


def get_public_deck(deck_id: int):
    """A deck that anyone may see (is_public = 1), with its owner's name; otherwise None."""
    return get_db().execute(
        "SELECT d.*, u.username,"
        " (SELECT COUNT(*) FROM decks x WHERE x.source_deck_id = d.id"
        "   AND x.deleted_at IS NULL) AS copies"
        " FROM decks d JOIN users u ON u.id = d.user_id"
        " WHERE d.id = ? AND d.is_public = 1 AND d.deleted_at IS NULL",
        (deck_id,)).fetchone()


# ----------------------------------------------------------------- trash
def purge_deleted(older_than: str) -> list:
    """Remove for good what was deleted before `older_than` (ISO time).

    Returns the image file names of the removed cards so the caller can delete the files.
    """
    conn = get_db()
    with conn:
        rows = conn.execute(
            "SELECT c.image_filename FROM cards c JOIN decks d ON d.id = c.deck_id"
            " WHERE c.image_filename IS NOT NULL AND"
            " ((c.deleted_at IS NOT NULL AND c.deleted_at < ?)"
            "  OR (d.deleted_at IS NOT NULL AND d.deleted_at < ?))",
            (older_than, older_than)).fetchall()
        conn.execute("DELETE FROM cards WHERE deleted_at IS NOT NULL AND deleted_at < ?",
                     (older_than,))
        conn.execute("DELETE FROM decks WHERE deleted_at IS NOT NULL AND deleted_at < ?",
                     (older_than,))   # their cards go too (ON DELETE CASCADE)
    return [row["image_filename"] for row in rows]


# ------------------------------------------------------------------- graph
def list_graph_cards(user_id: int, deck_id=None, limit: int = 400) -> list:
    """Active cards of the user's active decks (at most `limit`), for the constellation."""
    extra, params = _deck_filter(deck_id, "d.id")
    return get_db().execute(
        "SELECT c.id, c.deck_id, c.front, c.back, c.example, c.tags, c.box"
        " FROM cards c JOIN decks d ON d.id = c.deck_id"
        " WHERE d.user_id = ? AND c.deleted_at IS NULL AND d.deleted_at IS NULL" + extra +
        " ORDER BY c.deck_id, c.id LIMIT ?",
        (user_id, *params, limit),
    ).fetchall()


# ------------------------------------------------------- demo data helpers
def set_card_progress(card_id: int, box: int, next_review: str, correct: int, wrong: int) -> None:
    """Only used by the demo data script (demo.py)."""
    get_db().execute(
        "UPDATE cards SET box = ?, next_review = ?, correct_count = ?, wrong_count = ?,"
        " last_reviewed = ? WHERE id = ?",
        (box, next_review, correct, wrong, now(), card_id))
    get_db().commit()


def add_review_history(rows: list) -> None:
    """Insert many review_log rows at once (demo data): dicts with user_id, deck_id,
    card_id, review_date, correct, mode, box_before, box_after."""
    conn = get_db()
    with conn:
        conn.executemany(
            "INSERT INTO review_log (user_id, deck_id, card_id, review_date, reviewed_at,"
            " correct, mode, box_before, box_after)"
            " VALUES (:user_id, :deck_id, :card_id, :review_date, :review_date || 'T18:00:00',"
            " :correct, :mode, :box_before, :box_after)", rows)
