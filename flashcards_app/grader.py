"""Grading of typed (open-ended) answers with partial credit.

No external service is used. The algorithm compares the *words* of the typed answer with
the words of every accepted answer and allows small spelling mistakes:

1. Split both texts into words (letters and digits only, case ignored).
2. For every expected word find the most similar unused typed word. Two words match when
   difflib's similarity ratio is at least WORD_MATCH (0.8), so "бежат" matches "бежать".
3. recall = matched / expected words, precision = matched / typed words.
4. score = F1 = 2PR / (P + R).  Rambling lowers precision, missing words lower recall.
5. score >= FULL_AT counts as fully correct, score < ZERO_BELOW as wrong,
   in between the learner gets partial credit.

Complexity: with n typed words, m expected words and words of length L the loops cost
O(n * m * L^2) (SequenceMatcher is quadratic in word length). Answers are limited to
a few hundred characters, so this is instant.
"""
import re
from difflib import SequenceMatcher

from .answers import normalize

WORD_MATCH = 0.8
FULL_AT = 0.85
ZERO_BELOW = 0.3

_WORD_RE = re.compile(r"\w+", re.UNICODE)


def words(text: str) -> list:
    return _WORD_RE.findall(normalize(text))


def _f1(typed_words: list, expected_words: list) -> float:
    if not typed_words or not expected_words:
        return 0.0
    unused = list(typed_words)
    matched = 0
    for expected in expected_words:
        best_index, best_ratio = None, 0.0
        for index, candidate in enumerate(unused):
            ratio = SequenceMatcher(None, expected, candidate).ratio()
            if ratio > best_ratio:
                best_index, best_ratio = index, ratio
        if best_index is not None and best_ratio >= WORD_MATCH:
            matched += 1
            unused.pop(best_index)
    if matched == 0:
        return 0.0
    recall = matched / len(expected_words)
    precision = matched / len(typed_words)
    return 2 * precision * recall / (precision + recall)


def alternatives(back: str) -> list:
    """The back of a card may list several accepted answers: 'бежать; бегать'."""
    parts = [p for p in re.split(r"[;/]", back) if p.strip()]
    return parts if parts else [back]


def similarity(typed: str, back: str) -> float:
    """0..1 - how close the typed text is to the best accepted answer."""
    typed_words = words(typed)
    best = 0.0
    for option in alternatives(back) + [back]:
        best = max(best, _f1(typed_words, words(option)))
    return best


def fraction(typed: str, back: str) -> float:
    """Share of the points the answer deserves: 0, 1 or something in between."""
    score = similarity(typed, back)
    if score >= FULL_AT:
        return 1.0
    if score < ZERO_BELOW:
        return 0.0
    return round(score, 2)


def open_points(typed: str, back: str, points: float) -> float:
    return round(points * fraction(typed, back), 2)


def check_dictation(typed: str, expected: str) -> tuple:
    """Listening mode: did the learner type what was said?

    Returns (correct, exact). The comparison is the normal one first (case, spaces and
    punctuation at the edges ignored, alternatives separated by ';' or '/'); if that fails,
    small spelling mistakes are forgiven by the word-similarity grader above.
    exact is False when the answer was accepted only because of such a mistake.
    """
    from .answers import is_correct
    if is_correct(typed, expected):
        return True, True
    return fraction(typed, expected) >= 1.0, False
