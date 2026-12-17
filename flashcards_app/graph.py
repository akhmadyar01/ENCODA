"""Data for the "knowledge constellation" (pure functions: no Flask, no database).

Every card is a star and every deck is a sun. The browser draws the picture; this module
decides what is connected to what:

* every card is linked to its deck (so the picture is connected even without tags);
* two cards that share a tag are linked to each other (their stars pull together into a
  cluster). A tag group of k cards needs k*(k-1)/2 links if everyone is linked to everyone,
  which explodes for big groups, so groups larger than FULL_LINK_LIMIT only link each card to
  the next NEIGHBOURS cards of the group. Total links stay O(number of cards).
"""
from itertools import combinations

MAX_CARDS = 400
FULL_LINK_LIMIT = 8
NEIGHBOURS = 3


def split_tags(tags: str) -> list:
    """'verbs, b2' -> ['verbs', 'b2'] (the form already stores them lower-case)."""
    return [t.strip() for t in (tags or "").split(",") if t.strip()]


def tag_links(cards: list) -> list:
    """Links between cards that share a tag. Each pair appears once; weight = shared tags."""
    groups = {}
    for card in cards:
        for tag in card["tags"]:
            groups.setdefault(tag, []).append(card["id"])

    pairs = {}
    for tag, ids in groups.items():
        if len(ids) < 2:
            continue
        if len(ids) <= FULL_LINK_LIMIT:
            candidates = combinations(ids, 2)
        else:
            candidates = ((ids[i], ids[j]) for i in range(len(ids))
                          for j in range(i + 1, min(i + 1 + NEIGHBOURS, len(ids))))
        for a, b in candidates:
            key = (min(a, b), max(a, b))
            entry = pairs.setdefault(key, {"weight": 0, "tag": tag})
            entry["weight"] += 1
    return [{"source": f"c{a}", "target": f"c{b}", "type": "tag", "tag": e["tag"],
             "weight": e["weight"]} for (a, b), e in sorted(pairs.items())]


def build_graph(decks, cards, truncated: bool = False) -> dict:
    """decks / cards: rows (anything with item access). Returns the JSON for the page."""
    deck_items = [{"id": d["id"], "title": d["name"], "color": d["color"],
                   "category": d["category"]} for d in decks]
    known = {d["id"] for d in deck_items}
    card_items = [{"id": c["id"], "deck_id": c["deck_id"], "front": c["front"], "back": c["back"],
                   "example": c["example"], "tags": split_tags(c["tags"]),
                   "leitner_box": c["box"]} for c in cards if c["deck_id"] in known]

    links = [{"source": f"c{c['id']}", "target": f"d{c['deck_id']}", "type": "deck", "weight": 1}
             for c in card_items]
    links += tag_links(card_items)

    counts = {}
    for card in card_items:
        for tag in card["tags"]:
            counts[tag] = counts.get(tag, 0) + 1
    tags = [{"tag": t, "count": n} for t, n in sorted(counts.items(), key=lambda x: (-x[1], x[0]))]
    return {"decks": deck_items, "cards": card_items, "links": links, "tags": tags,
            "truncated": truncated}
