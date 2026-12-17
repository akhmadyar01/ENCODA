"""Leitner boxes and the priority queue.

Pure logic: no Flask and no database, so it is easy to test and to explain.

Leitner system
    Every card lives in a box from 1 to 5. A correct answer moves the card one box up,
    a wrong answer sends it back to box 1. Each box has a review interval (in days).

Priority queue (heapq)
    Of all cards that are due today, the one with the highest priority is shown first:
        priority = days overdue + DIFFICULTY_WEIGHT * (number of wrong answers, max 5)
    heapq is a min-heap, so the priority is stored negated.

Complexity for n due cards:
    build the heap with heapify  O(n)
    take the best card (heappop)  O(log n)
    update one card after an answer  O(1)
"""
import heapq
from datetime import date, timedelta

NUM_BOXES = 5
BOX_INTERVAL_DAYS = {1: 1, 2: 2, 3: 4, 4: 7, 5: 14}
DIFFICULTY_WEIGHT = 2
MAX_WRONG_COUNTED = 5


def _clamp_box(box: int) -> int:
    return min(max(box, 1), NUM_BOXES)


def next_box(box: int, correct: bool) -> int:
    """Correct -> one box up (box 5 stays 5). Wrong -> back to box 1."""
    if not correct:
        return 1
    return min(_clamp_box(box) + 1, NUM_BOXES)


def next_review_date(box: int, today: date) -> date:
    return today + timedelta(days=BOX_INTERVAL_DAYS[_clamp_box(box)])


def priority(next_review: date, wrong_count: int, today: date) -> int:
    overdue = max((today - next_review).days, 0)
    return overdue + DIFFICULTY_WEIGHT * min(wrong_count, MAX_WRONG_COUNTED)


def build_queue(cards, today: date) -> list:
    """Heap of (-priority, card_id, card) for the cards that are due on `today`."""
    heap = []
    for card in cards:
        try:
            due = date.fromisoformat(card["next_review"])
        except (TypeError, ValueError):  # damaged date in the database: treat as due today
            due = today
        if due <= today:
            heap.append((-priority(due, card["wrong_count"], today), card["id"], card))
    heapq.heapify(heap)
    return heap


def next_card(cards, today: date):
    """The due card with the highest priority, or None when nothing is due."""
    heap = build_queue(cards, today)
    if not heap:
        return None
    return heapq.heappop(heap)[2]


def goal_progress(done: int, goal: int) -> dict:
    goal = max(goal, 1)
    return {"done": done, "goal": goal,
            "pct": min(100, round(100 * done / goal)), "reached": done >= goal}


def box_stats(counts: dict) -> list:
    """Data for the 'cards per box' chart; counts maps box number -> number of cards."""
    biggest = max(counts.values(), default=0)
    stats = []
    for box in range(1, NUM_BOXES + 1):
        count = counts.get(box, 0)
        stats.append({"box": box, "count": count, "days": BOX_INTERVAL_DAYS[box],
                      "pct": round(100 * count / biggest) if biggest else 0})
    return stats
