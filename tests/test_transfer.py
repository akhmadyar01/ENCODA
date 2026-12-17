import json

import pytest

from flashcards_app import transfer


def rows(text, fmt="auto"):
    return transfer.parse(text, fmt)[0]["cards"]


def test_detect_formats():
    assert transfer.detect_format('{"cards": []}') == "json"
    assert transfer.detect_format("[1]") == "json"
    assert transfer.detect_format("a\tb") == "quizlet"
    assert transfer.detect_format("a,b") == "csv"


def test_quizlet_parse():
    cards = rows("apple\tяблоко\n\npear\tгруша\n")
    assert [(c["front"], c["back"]) for c in cards] == [("apple", "яблоко"), ("pear", "груша")]


def test_csv_with_header_and_aliases():
    cards = rows("term,definition,tags\ndog,собака,animals\n")
    assert cards[0] == {"front": "dog", "back": "собака", "example": "", "tags": "animals"}


def test_csv_without_header_semicolon_and_quotes():
    cards = rows('"hello, world";привет\nbye;пока\n')
    assert cards[0]["front"] == "hello, world" and cards[1]["back"] == "пока"


def test_json_variants():
    assert rows('[["a","b"],{"term":"c","definition":"d","tags":["x","y"]}]')[1]["tags"] == "x, y"
    groups = transfer.parse('{"name":"N","cards":[{"front":"a","back":"b"}]}')
    assert groups[0]["name"] == "N"
    groups = transfer.parse('{"decks":[{"name":"A","cards":[]},{"name":"B","cards":[]}]}')
    assert [g["name"] for g in groups] == ["A", "B"]


@pytest.mark.parametrize("text", ["", "   \n", "{broken", '{"cards": 5}'])
def test_bad_input_raises_translation_key(text):
    with pytest.raises(transfer.TransferError) as err:
        transfer.parse(text)
    assert str(err.value).startswith("err_import_")


def test_decode_handles_bom_cp1251_and_size():
    assert transfer.decode("﻿привет".encode("utf-8")) == "привет"
    assert transfer.decode("привет".encode("cp1251")) == "привет"
    with pytest.raises(transfer.TransferError):
        transfer.decode(b"x" * (transfer.MAX_FILE_BYTES + 1))


def test_clean_cards_skips_invalid_and_duplicates():
    data = [{"front": "a", "back": "b", "example": "", "tags": ""},
            {"front": "A", "back": "again", "example": "", "tags": ""},
            {"front": "", "back": "x", "example": "", "tags": ""},
            {"front": "long", "back": "x" * 501, "example": "", "tags": ""},
            {"front": "old", "back": "x", "example": "", "tags": ""}]
    cards, skipped = transfer.clean_cards(data, existing_fronts=["Old"])
    assert [c["front"] for c in cards] == ["a"]
    assert skipped == {"invalid": 2, "duplicate": 2, "limit": 0}


def test_clean_cards_limit():
    data = [{"front": str(i), "back": "b", "example": "", "tags": ""}
            for i in range(transfer.MAX_CARDS + 5)]
    cards, skipped = transfer.clean_cards(data)
    assert len(cards) == transfer.MAX_CARDS and skipped["limit"] == 5


def test_tags_are_normalised_on_import():
    cards, _ = transfer.clean_cards([{"front": "a", "back": "b", "example": "", "tags": "X, x ,Y"}])
    assert cards[0]["tags"] == "x, y"


CARDS = [{"front": "=cmd", "back": "ответ, с запятой", "example": "ex", "tags": "t"},
         {"front": "line\nbreak", "back": "tab\there", "example": "", "tags": ""}]


def test_csv_round_trip_and_formula_guard():
    text = transfer.to_csv(CARDS)
    assert text.startswith("﻿") and "'=cmd" in text
    back = rows(text.lstrip("﻿"))
    assert back[0]["front"] == "=cmd" and back[0]["back"] == "ответ, с запятой"
    assert back[1]["front"] == "line\nbreak"


def test_quizlet_export_is_one_line_per_card():
    lines = transfer.to_quizlet(CARDS).strip().split("\n")
    assert len(lines) == 2 and all(l.count("\t") == 1 for l in lines)


def test_json_round_trip():
    deck = {"name": "D", "description": "x", "category": "c"}
    text = transfer.to_json(transfer.deck_dict(deck, CARDS))
    group = transfer.parse(text)[0]
    assert group["name"] == "D" and len(group["cards"]) == 2 and json.loads(text)["category"] == "c"


def test_file_slug():
    assert transfer.file_slug("My deck!", "x") == "My-deck"
    assert transfer.file_slug("Химия", "deck-3") == "deck-3"


# ------------------------------------------------------------ sections and tags
SECTIONED = ("# drinks\nwater\tвода\ntea\tчай\n"
             "# fruits, food\napple\tяблоко\npear\tгруша\n\n# veg\ncarrot\tморковь\n")


def test_hash_lines_tag_the_cards_below_them():
    cards = rows(SECTIONED)
    assert [(c["front"], c["tags"]) for c in cards] == [
        ("water", "drinks"), ("tea", "drinks"), ("apple", "fruits, food"),
        ("pear", "fruits, food"), ("carrot", "veg")]


def test_format_is_detected_when_the_first_line_is_a_section_title():
    assert transfer.detect_format(SECTIONED) == "quizlet"


def test_third_and_fourth_columns_are_example_and_tags():
    cards = rows("dog\tсобака\tThe dog runs.\tanimals\n")
    assert cards[0] == {"front": "dog", "back": "собака", "example": "The dog runs.", "tags": "animals"}


def test_section_tags_and_column_tags_are_combined():
    cards = rows("# unit 1\ndog\tсобака\t\tanimals\n")
    assert cards[0]["tags"] == "unit 1, animals"


def test_tsv_header_row_is_skipped():
    cards = rows("front\tback\texample\ttags\ncat\tкошка\t\t\n")
    assert [c["front"] for c in cards] == ["cat"]


def test_card_starting_with_hash_but_with_tab_is_a_card():
    assert rows("#1\tпервый\n")[0]["front"] == "#1"


def test_add_tags_to_every_row():
    base = rows("a\tb\n")
    base[0]["tags"] = "x"
    out = transfer.add_tags(base + rows("c\td\n"), " unit 3 ")
    assert [r["tags"] for r in out] == ["x, unit 3", "unit 3"]
    assert transfer.add_tags(base, "  ") == base


def test_sections_survive_cleaning_and_are_normalised():
    cards, _ = transfer.clean_cards(rows("# Drinks, DRINKS\nwater\tвода\n"))
    assert cards[0]["tags"] == "drinks"
