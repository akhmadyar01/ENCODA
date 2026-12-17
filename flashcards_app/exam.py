"""Timed tests: building questions from a deck and scoring the answers (pure logic).

Question types
    mc     multiple choice: the front of a card, four possible backs
    open   open-ended: the learner types the back; graded by grader.py (partial credit)
    match  matching: four fronts, four backs in another order
"""
import json
import random
from datetime import datetime, timedelta

from . import grader
from .answers import normalize

TYPES = ("mc", "open", "match")
DEFAULT_POINTS = {"mc": 1, "open": 3, "match": 2}
MC_OPTIONS = 4
MATCH_PAIRS = 4
MIN_MINUTES, MAX_MINUTES = 1, 180
MIN_QUESTIONS, MAX_QUESTIONS = 1, 50
MIN_POINTS, MAX_POINTS = 0.5, 20
GRACE_SECONDS = 10   # answers arriving a little after the deadline (slow network) still count


# ------------------------------------------------------------------ settings
def available_types(cards) -> list:
    """Which question types this deck can support."""
    distinct_backs = {normalize(c["back"]) for c in cards}
    types = []
    if cards:
        types.append("open")
    if len(cards) >= MC_OPTIONS and len(distinct_backs) >= MC_OPTIONS:
        types.append("mc")
    if len(cards) >= MATCH_PAIRS and len(distinct_backs) >= MATCH_PAIRS:
        types.append("match")
    return types


def _number(text, low, high, as_int=False):
    try:
        value = float(str(text).strip().replace(",", "."))
    except ValueError:
        return None
    if value != value or not low <= value <= high:   # NaN check and range check
        return None
    if as_int:
        return int(value) if value == int(value) else None
    return round(value * 2) / 2   # points go in steps of 0.5


def validate_settings(form, cards) -> tuple:
    """Return (settings, errors). errors maps a field name to a translation key."""
    errors = {}
    if not cards:
        return {}, {"general": "err_test_no_cards"}
    allowed = available_types(cards)

    minutes = _number(form.get("minutes", ""), MIN_MINUTES, MAX_MINUTES, as_int=True)
    if minutes is None:
        errors["minutes"] = "err_test_duration"
    count = _number(form.get("count", ""), MIN_QUESTIONS, MAX_QUESTIONS, as_int=True)
    if count is None:
        errors["count"] = "err_test_count"

    chosen = [t for t in TYPES if form.get(f"use_{t}")]
    if not chosen:
        errors["types"] = "err_test_types"
    elif any(t not in allowed for t in chosen):
        errors["types"] = "err_test_type_unavailable"

    points = {}
    for qtype in TYPES:
        if qtype in chosen:
            value = _number(form.get(f"points_{qtype}", ""), MIN_POINTS, MAX_POINTS)
            if value is None:
                errors[f"points_{qtype}"] = "err_test_points"
            points[qtype] = value
    if errors:
        return {}, errors
    return {"minutes": minutes, "count": count, "types": chosen, "points": points}, {}


# ------------------------------------------------------------------ building
def build_questions(cards, settings: dict, rng=random) -> list:
    """Create the list of questions. Cards are not repeated until the deck is used up."""
    cards = list(cards)
    pool = []

    def take(n):
        picked = []
        while len(picked) < n:
            if not pool:
                pool.extend(rng.sample(cards, len(cards)))
            card = pool.pop()
            if card["id"] not in {c["id"] for c in picked}:
                picked.append(card)
            elif len(cards) <= len(picked):
                break
        return picked

    types = settings["types"]
    questions = []
    for index in range(settings["count"]):
        qtype = types[index % len(types)]
        points = settings["points"][qtype]
        if qtype == "match":
            pairs = _distinct_pairs(take, cards)
            rights = list(range(len(pairs)))
            rng.shuffle(rights)
            payload = {"pairs": [{"front": p["front"], "back": p["back"]} for p in pairs],
                       "order": rights}   # right-hand column shows backs in this order
            questions.append({"qtype": qtype, "points": points, "card_id": pairs[0]["id"],
                              "payload": payload})
        else:
            card = take(1)[0]
            payload = {"front": card["front"], "back": card["back"],
                       "tags": card["tags"] or ""}
            if qtype == "mc":
                payload["options"], payload["correct"] = _options(card, cards, rng)
            questions.append({"qtype": qtype, "points": points, "card_id": card["id"],
                              "payload": payload})
    rng.shuffle(questions)
    return questions


def _distinct_pairs(take, cards) -> list:
    """Four cards whose backs differ (otherwise a matching question has two right answers)."""
    pairs, seen = [], set()
    for _ in range(len(cards) * 3):          # cap: the deck is checked to have enough variety
        card = take(1)[0]
        key = normalize(card["back"])
        if key not in seen:
            seen.add(key)
            pairs.append(card)
        if len(pairs) == MATCH_PAIRS:
            break
    return pairs


def _options(card, cards, rng) -> tuple:
    correct = normalize(card["back"])
    others, seen = [], {correct}
    for other in rng.sample(cards, len(cards)):
        key = normalize(other["back"])
        if key not in seen:
            seen.add(key)
            others.append(other["back"])
        if len(others) == MC_OPTIONS - 1:
            break
    options = others + [card["back"]]
    rng.shuffle(options)
    return options, options.index(card["back"])


# ------------------------------------------------------------------ scoring
def score_question(question: dict, answer) -> float:
    """Points earned for one question. answer is whatever the form gave (may be junk)."""
    qtype, points, payload = question["qtype"], question["points"], question["payload"]
    if qtype == "mc":
        return points if _as_int(answer) == payload["correct"] else 0.0
    if qtype == "open":
        return grader.open_points(str(answer or ""), payload["back"], points)
    if qtype == "match":
        pairs = payload["pairs"]
        chosen = answer if isinstance(answer, list) else []
        right = 0
        for left_index in range(len(pairs)):
            picked = _as_int(chosen[left_index]) if left_index < len(chosen) else None
            if picked is not None and 0 <= picked < len(pairs) \
                    and payload["order"][picked] == left_index:
                right += 1
        return round(points * right / len(pairs), 2)
    return 0.0


def _as_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def status(earned: float, points: float) -> str:
    if earned >= points:
        return "correct"
    return "partial" if earned > 0 else "wrong"


def total(questions) -> float:
    return round(sum(q["points"] for q in questions), 2)


# ------------------------------------------------------------------ time
def deadline(started: datetime, minutes: int) -> datetime:
    return started + timedelta(minutes=minutes)


def seconds_left(deadline_at: datetime, current: datetime) -> int:
    return max(0, int((deadline_at - current).total_seconds()))


def accepts_answers(deadline_at: datetime, current: datetime) -> bool:
    return current <= deadline_at + timedelta(seconds=GRACE_SECONDS)


# ------------------------------------------------------------------ advice
def review_topics(results) -> dict:
    """What to study: tags of missed questions (most points lost first) and the cards."""
    tag_loss, cards, seen = {}, [], set()
    for item in results:
        lost = item["points"] - item["earned"]
        if lost <= 0:
            continue
        fronts = ([p["front"] + " - " + p["back"] for p in item["payload"]["pairs"]]
                  if item["qtype"] == "match"
                  else [item["payload"]["front"] + " - " + item["payload"]["back"]])
        for text in fronts:
            if text not in seen:
                seen.add(text)
                cards.append(text)
        for tag in filter(None, (t.strip() for t in item["payload"].get("tags", "").split(","))):
            tag_loss[tag] = tag_loss.get(tag, 0) + lost
    tags = sorted(tag_loss, key=lambda t: (-tag_loss[t], t))
    return {"tags": tags, "cards": cards}


def verdict_key(earned: float, maximum: float) -> str:
    share = earned / maximum if maximum else 0
    if share >= 0.9:
        return "test_verdict_great"
    if share >= 0.7:
        return "test_verdict_good"
    if share >= 0.5:
        return "test_verdict_ok"
    return "test_verdict_low"


def dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False)
