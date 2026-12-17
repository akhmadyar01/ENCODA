"""Checking typed answers.

The back of a card may list several accepted answers separated by ';' or '/',
for example "бежать; бегать". The comparison ignores case, extra spaces and
punctuation at the start and end.
"""
import re
import unicodedata

_EDGE_CHARS = " .,!?;:'\"()"


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"\s+", " ", text)
    return text.strip(_EDGE_CHARS)


def accepted_answers(back: str) -> set:
    options = {normalize(back)}
    for part in re.split(r"[;/]", back):
        options.add(normalize(part))
    options.discard("")
    return options


def is_correct(typed: str, back: str) -> bool:
    answer = normalize(typed)
    return bool(answer) and answer in accepted_answers(back)
