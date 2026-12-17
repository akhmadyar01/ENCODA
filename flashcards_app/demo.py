"""Demo data for the presentation: one ready account with decks, cards and two weeks of
learning history, so the statistics and the constellation have something to show.

Run it with:  python seed_demo.py     (login: demo / demo12345)
It never touches other accounts and does nothing if the demo account already exists.
"""
import random
from datetime import date, timedelta

from . import repository, scheduler, security, validators

DEMO_EMAIL = "demo@encoda.test"
DEMO_USERNAME = "demo"
DEMO_PASSWORD = "demo12345"

DECKS = [
    {"name": "English: food and drinks", "category": "English", "color": "#81d8d0", "public": 1,
     "description": "Everyday words, grouped by topic with tags.",
     "cards": [
         ("water", "вода", "drinks", "I drink water every day."), ("tea", "чай", "drinks", ""),
         ("coffee", "кофе", "drinks", ""), ("milk", "молоко", "drinks", ""),
         ("juice", "сок", "drinks", ""), ("apple", "яблоко", "fruits", "An apple a day."),
         ("pear", "груша", "fruits", ""), ("banana", "банан", "fruits", ""),
         ("orange", "апельсин", "fruits", ""), ("grape", "виноград", "fruits", ""),
         ("carrot", "морковь", "vegetables", ""), ("potato", "картофель", "vegetables", ""),
         ("onion", "лук", "vegetables", ""), ("cucumber", "огурец", "vegetables", ""),
         ("tomato", "помидор", "vegetables", "")]},
    {"name": "English: animals", "category": "English", "color": "#c4b5fd", "public": 0,
     "description": "Animals and where they live.",
     "cards": [
         ("dog", "собака", "pets", "The dog runs."), ("cat", "кошка", "pets", ""),
         ("hamster", "хомяк", "pets", ""), ("horse", "лошадь", "farm", ""),
         ("cow", "корова", "farm", ""), ("sheep", "овца", "farm", ""),
         ("wolf", "волк", "wild", ""), ("bear", "медведь", "wild", ""),
         ("fox", "лиса", "wild", ""), ("eagle", "орёл", "wild", "")]},
    {"name": "Қазақша: сәлемдесу", "category": "Kazakh", "color": "#f5a3c7", "public": 1,
     "description": "First phrases in Kazakh.",
     "cards": [
         ("сәлем", "hello", "phrases", ""), ("рақмет", "thank you", "phrases", ""),
         ("кешіріңіз", "excuse me", "phrases", ""), ("қош бол", "goodbye", "phrases", ""),
         ("су", "water", "words", ""), ("нан", "bread", "words", ""),
         ("үй", "house", "words", ""), ("дос", "friend", "words", "")]},
]

HISTORY_DAYS = 14
SKIPPED_DAYS_AGO = (9,)          # one missed day, so "best streak" and "current streak" differ


def seed(today: date = None):
    """Create the demo account. Returns the user id, or None when it already exists."""
    today = today or date.today()
    if repository.find_user_by_login(DEMO_USERNAME):
        return None
    rng = random.Random(2026)
    user_id = repository.create_user(DEMO_EMAIL, DEMO_USERNAME,
                                     security.hash_password(DEMO_PASSWORD), "en")

    cards = []                                   # (deck_id, card_id)
    for spec in DECKS:
        deck_id = repository.create_deck(user_id, {
            "name": spec["name"], "description": spec["description"],
            "category": spec["category"], "color": spec["color"], "is_public": spec["public"]})
        for front, back, tags, example in spec["cards"]:
            data = {"front": front, "back": back, "example": example,
                    "tags": validators.normalize_tags(tags)}
            cards.append((deck_id, repository.create_card(deck_id, data, None)))

    # Learning progress: mostly middle boxes, some cards due today.
    for deck_id, card_id in cards:
        box = rng.choice([1, 1, 2, 2, 3, 3, 4, 5])
        due_in = scheduler.BOX_INTERVAL_DAYS[box] - rng.randint(0, 2)
        next_review = today + timedelta(days=max(due_in, -1))
        if rng.random() < 0.25:
            next_review = today                  # due today: the demo can start studying at once
        repository.set_card_progress(card_id, box, next_review.isoformat(),
                                     correct=rng.randint(1, 8), wrong=rng.randint(0, 4))

    # Two weeks of history; accuracy grows from about 55% to 85%.
    history = []
    for days_ago in range(HISTORY_DAYS, 0, -1):
        if days_ago in SKIPPED_DAYS_AGO:
            continue
        day = (today - timedelta(days=days_ago)).isoformat()
        accuracy = 0.55 + 0.30 * (HISTORY_DAYS - days_ago) / HISTORY_DAYS
        for _ in range(rng.randint(6, 18)):
            deck_id, card_id = rng.choice(cards)
            correct = rng.random() < accuracy
            history.append({"user_id": user_id, "deck_id": deck_id, "card_id": card_id,
                            "review_date": day, "correct": int(correct),
                            "mode": rng.choice(["flip", "flip", "type", "listen"]),
                            "box_before": 1, "box_after": 2 if correct else 1})
    repository.add_review_history(history)
    return user_id
