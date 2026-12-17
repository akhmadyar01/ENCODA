-- Database schema for the flashcard website (SQLite).
-- Safe to run on every start: every statement uses IF NOT EXISTS.

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    email         TEXT NOT NULL UNIQUE COLLATE NOCASE,
    username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    language      TEXT NOT NULL DEFAULT 'en',
    daily_goal    INTEGER NOT NULL DEFAULT 20,
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS decks (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name           TEXT NOT NULL,
    description    TEXT NOT NULL DEFAULT '',
    category       TEXT NOT NULL DEFAULT '',
    color          TEXT NOT NULL DEFAULT '#8b5cf6',
    is_public      INTEGER NOT NULL DEFAULT 0,
    source_deck_id INTEGER REFERENCES decks(id) ON DELETE SET NULL,
    created_at     TEXT NOT NULL,
    deleted_at     TEXT
);

-- box / next_review / wrong_count are used by the Leitner scheduler (step 2).
CREATE TABLE IF NOT EXISTS cards (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    deck_id        INTEGER NOT NULL REFERENCES decks(id) ON DELETE CASCADE,
    front          TEXT NOT NULL,
    back           TEXT NOT NULL,
    example        TEXT NOT NULL DEFAULT '',
    tags           TEXT NOT NULL DEFAULT '',
    image_filename TEXT,
    box            INTEGER NOT NULL DEFAULT 1,
    next_review    TEXT NOT NULL,
    wrong_count    INTEGER NOT NULL DEFAULT 0,
    correct_count  INTEGER NOT NULL DEFAULT 0,
    last_reviewed  TEXT,
    created_at     TEXT NOT NULL,
    deleted_at     TEXT
);

-- One row per answer; statistics (cards per day, accuracy, streak) read from here.
CREATE TABLE IF NOT EXISTS review_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    deck_id     INTEGER REFERENCES decks(id) ON DELETE SET NULL,
    card_id     INTEGER REFERENCES cards(id) ON DELETE SET NULL,
    review_date TEXT NOT NULL,
    reviewed_at TEXT NOT NULL,
    correct     INTEGER NOT NULL,
    mode        TEXT NOT NULL DEFAULT 'flip',
    box_before  INTEGER,
    box_after   INTEGER
);

CREATE TABLE IF NOT EXISTS password_resets (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used       INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_decks_user      ON decks(user_id);
CREATE INDEX IF NOT EXISTS idx_cards_deck      ON cards(deck_id);
CREATE INDEX IF NOT EXISTS idx_cards_due       ON cards(deck_id, next_review);
CREATE INDEX IF NOT EXISTS idx_log_user_date   ON review_log(user_id, review_date);
CREATE INDEX IF NOT EXISTS idx_resets_hash     ON password_resets(token_hash);

CREATE TABLE IF NOT EXISTS exams (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id          INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    deck_id          INTEGER REFERENCES decks(id) ON DELETE SET NULL,
    deck_name        TEXT NOT NULL,
    started_at       TEXT NOT NULL,
    deadline_at      TEXT NOT NULL,
    duration_minutes INTEGER NOT NULL,
    finished_at      TEXT,
    score            REAL,
    max_score        REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS exam_questions (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_id   INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    position  INTEGER NOT NULL,
    card_id   INTEGER,
    qtype     TEXT NOT NULL,
    points    REAL NOT NULL,
    payload   TEXT NOT NULL,
    answer    TEXT,
    earned    REAL
);

CREATE INDEX IF NOT EXISTS idx_exams_user ON exams(user_id, deck_id);
CREATE INDEX IF NOT EXISTS idx_examq_exam ON exam_questions(exam_id);
