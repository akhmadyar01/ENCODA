from datetime import date, timedelta

import pytest

from flashcards_app import scheduler as s

TODAY = date(2026, 12, 7)


def card(card_id, overdue_days=0, wrong=0, next_review=None):
    due = next_review or (TODAY - timedelta(days=overdue_days)).isoformat()
    return {"id": card_id, "next_review": due, "wrong_count": wrong}


@pytest.mark.parametrize("box,correct,expected", [
    (1, True, 2), (2, True, 3), (4, True, 5), (5, True, 5),   # correct: one box up, max 5
    (1, False, 1), (3, False, 1), (5, False, 1),              # wrong: back to box 1
    (0, True, 2), (9, True, 5),                               # damaged box numbers are clamped
])
def test_next_box(box, correct, expected):
    assert s.next_box(box, correct) == expected


def test_review_intervals_follow_the_boxes():
    days = [(s.next_review_date(box, TODAY) - TODAY).days for box in range(1, 6)]
    assert days == [1, 2, 4, 7, 14]


def test_more_overdue_cards_come_first():
    queue = s.build_queue([card(1, overdue_days=1), card(2, overdue_days=5)], TODAY)
    assert s.next_card([card(1, 1), card(2, 5)], TODAY)["id"] == 2
    assert queue[0][1] == 2


def test_difficult_cards_come_before_slightly_overdue_ones():
    # 0 days overdue but 2 mistakes (priority 4) beats 3 days overdue (priority 3)
    assert s.next_card([card(1, overdue_days=3), card(2, wrong=2)], TODAY)["id"] == 2


def test_wrong_count_is_capped():
    assert s.priority(TODAY, 5, TODAY) == s.priority(TODAY, 50, TODAY)


def test_equal_priority_uses_lowest_id():
    assert s.next_card([card(7), card(3), card(5)], TODAY)["id"] == 3


def test_future_cards_are_not_in_the_queue():
    future = (TODAY + timedelta(days=2)).isoformat()
    assert s.build_queue([card(1, next_review=future)], TODAY) == []
    assert s.next_card([card(1, next_review=future)], TODAY) is None


def test_empty_input_gives_no_card():
    assert s.next_card([], TODAY) is None


def test_damaged_date_is_treated_as_due_today():
    assert s.next_card([card(1, next_review="not-a-date")], TODAY)["id"] == 1


def test_queue_pops_in_priority_order():
    import heapq
    cards = [card(1, 0), card(2, 4), card(3, 2), card(4, 1, wrong=3)]
    heap = s.build_queue(cards, TODAY)
    order = [heapq.heappop(heap)[1] for _ in range(len(cards))]
    assert order == [4, 2, 3, 1]   # priorities 7, 4, 2, 0


def test_goal_progress():
    assert s.goal_progress(5, 20) == {"done": 5, "goal": 20, "pct": 25, "reached": False}
    assert s.goal_progress(30, 20)["pct"] == 100 and s.goal_progress(30, 20)["reached"]
    assert s.goal_progress(0, 0)["goal"] == 1   # never divide by zero


def test_box_stats():
    stats = s.box_stats({1: 4, 3: 2})
    assert [b["count"] for b in stats] == [4, 0, 2, 0, 0]
    assert stats[0]["pct"] == 100 and stats[2]["pct"] == 50
    assert all(b["pct"] == 0 for b in s.box_stats({}))
