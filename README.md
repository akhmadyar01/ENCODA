# ENCODA - flashcard learning website
https://akhmadyar01.pythonanywhere.com/

ENCODA is a web application for learning with flashcards. You create decks and cards, study them
with spaced repetition, take timed tests, see your progress, share decks with other users and
explore how your cards are connected.

Final project, **Intermediate level** (Python 3, Flask, SQLite).
Interface languages: **English, Russian, Kazakh**. Light and dark theme. Works on phones.

## Features

**Accounts and security**
- Register with email + username, log in with either one, "forgot password" with a one-time token
- Passwords are hashed (werkzeug), reset tokens are stored only as SHA-256 hashes
- CSRF protection on every form and fetch request, ownership checks (you get 404 for other people's data)

**Decks and cards**
- Decks with name, description, category, colour, public/private switch
- Cards with front, back, example, tags and an optional image (type and size checked)
- Soft delete with an **Undo** toast and a restore endpoint; deleted items are purged after 7 days

**Studying**
- Three modes: **flip** card, **type the answer**, **listen** (text-to-speech, language auto-detected)
- Spaced repetition: **Leitner boxes** + **priority queue (heapq)**
- Daily goal, streaks, "practice anyway" mode that does not change the schedule

**Tests**
- Choose duration; multiple choice (1 point), matching (2), open-ended (3)
- Open answers are graded by my own fuzzy grader (`grader.py`), with partial credit
- Final score, e.g. 25/30, and a list of topics (tags) to repeat

**Statistics**
- Cards per stage, accuracy by day, streaks, calendar of activity (drawn with HTML/CSS, no chart library)

**Import / export / sharing**
- Import and export CSV, JSON and Quizlet text (Tab-separated), `#` lines create tags
- **Explore**: public decks of other users, copy a deck to your account

**Knowledge constellation**
- All your cards as a force-directed graph on a canvas; cards with shared tags are linked; click and search

## Run

    python -m venv .venv
    .venv\Scripts\activate          (Windows PowerShell may need: Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass)
    source .venv/bin/activate       (macOS / Linux)
    pip install -r requirements.txt
    python app.py

Open http://127.0.0.1:5000 (or http://encoda.localhost:5000).
The database `instance/flashcards.sqlite` is created automatically on the first start.

**Demo account** (decks, cards and two weeks of history for the presentation):

    python seed_demo.py             # login: demo / demo12345

## Tests

    python -m pytest -q             # 321 tests

## Architecture

    routes (blueprints)  ->  pure logic modules  ->  repository.py  ->  SQLite
    auth, decks, study,      scheduler, grader,      ALL SQL is here    schema.sql
    exams, stats, ...        exam, graph, progress,
                             transfer, answers

    Browser <-> Flask (blueprints) <-> repository.py <-> instance/flashcards.sqlite
                  |
                  +-- templates (Jinja2) + static (CSS, JS: app.js, speech.js, graph.js)

Rules I followed: routes never write SQL; algorithms are "pure" functions without Flask or database,
so they are easy to test; every user-visible text goes through `t()` (three languages).

| Module | Job |
|---|---|
| `__init__.py` | app factory, registers blueprints, runs the purge of old deleted items |
| `auth.py`, `security.py` | register/login/reset, hashing, CSRF, safe redirects |
| `decks.py`, `uploads.py`, `validators.py` | decks and cards CRUD, image check, input validation |
| `study.py`, `answers.py` | study modes, answer checking and normalisation |
| `scheduler.py` | **Leitner boxes + heapq priority queue** |
| `grader.py` | **own fuzzy grader** for open answers |
| `exam.py`, `exams.py` | **test builder and scorer**, routes |
| `graph.py`, `constellation.py` | **tag links for the constellation**, JSON for the canvas |
| `progress.py`, `stats.py` | streaks, calendar, statistics page |
| `transfer.py`, `portability.py` | **CSV/JSON/Quizlet parser and exporter**, routes |
| `explore.py` | public decks, copy |
| `speech.py` | language detection for text-to-speech |
| `undo.py`, `maintenance.py` | soft delete responses, purge |
| `repository.py`, `db.py`, `schema.sql` | all SQL, migrations, 7 tables |
| `demo.py` | demo data |

Database tables: `users`, `decks`, `cards`, `review_log`, `password_resets`, `exams`, `exam_questions`.

## Algorithms and complexity (n = number of cards)

| Algorithm | Idea | Complexity |
|---|---|---|
| Leitner + priority queue (`scheduler.py`) | correct: box+1, wrong: box 1; intervals 1/2/4/7/14 days; priority = days overdue + 2·min(wrong,5) | build heap O(n), next card O(log n) |
| Fuzzy grader (`grader.py`) | words are matched with difflib similarity ≥ 0.8, score = F1 of matched words; full mark from 0.85, zero below 0.3 | O(n·m·L²) for n typed words, m expected words of length L (answers are short, so instant) |
| Test builder (`exam.py`) | picks questions, makes distractors, adds up points, checks deadline (+10 s grace) | O(n) |
| Constellation links (`graph.py`) | cards with the same tag are linked: all pairs if the group ≤ 8, otherwise each card to its next 3 neighbours | O(n·t) for t tags per card: at most 8 pairs or 3 neighbours per card, so links stay linear |
| Force layout (`graph.js`) | repulsion between nodes, springs on links, cooling | O(n²) per frame (limited by the number of cards) |
| Streaks (`progress.py`) | sorted set of dates, one pass | O(d log d) for d active days |

## Validation and edge cases

Email/username/password rules, length limits, empty decks and cards, a damaged date in the database
(treated as due today), wrong CSV formats (format detected from the first data line), huge or non-image
uploads, duplicate usernames, other users' ids, expired reset tokens, double submit of a test,
a test answered after the deadline, and so on. Each case has a test.

## Use of AI assistance (declaration)

I built this project with the help of an AI assistant (Claude by Anthropic) which wrote and explained a
large part of the code under my direction: I chose the topic, the features, the design, the languages and
the colours, tested everything by hand in the browser, reported the bugs and decided what to keep.
I can explain every module and algorithm listed above. The tests and the git history show how the
project grew.

## Libraries

Only **Flask** (web framework) and **pytest** (tests). Everything else is the Python standard library
(`sqlite3`, `heapq`, `difflib`, `csv`, `json`, `datetime`).
