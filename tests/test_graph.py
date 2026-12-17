import pytest

from flashcards_app import graph


def card(i, tags="", deck=1, box=1):
    return {"id": i, "deck_id": deck, "front": f"f{i}", "back": f"b{i}", "example": "",
            "tags": tags, "box": box}


DECKS = [{"id": 1, "name": "A", "color": "#8b5cf6", "category": "x"},
         {"id": 2, "name": "B", "color": "#81d8d0", "category": ""}]


# ------------------------------------------------------------------ pure logic
def test_split_tags():
    assert graph.split_tags("a, b ,,c") == ["a", "b", "c"]
    assert graph.split_tags("") == [] and graph.split_tags(None) == []


def test_every_card_is_linked_to_its_deck_even_without_tags():
    data = graph.build_graph(DECKS, [card(1), card(2, deck=2)])
    links = {(l["source"], l["target"]) for l in data["links"]}
    assert links == {("c1", "d1"), ("c2", "d2")}
    assert all(l["type"] == "deck" for l in data["links"])


def test_shared_tag_links_two_cards_once():
    data = graph.build_graph(DECKS, [card(1, "a, b"), card(2, "b, a"), card(3, "c")])
    tag_links = [l for l in data["links"] if l["type"] == "tag"]
    assert len(tag_links) == 1 and tag_links[0]["weight"] == 2
    assert {tag_links[0]["source"], tag_links[0]["target"]} == {"c1", "c2"}


def test_tags_link_across_decks():
    data = graph.build_graph(DECKS, [card(1, "x", deck=1), card(2, "x", deck=2)])
    assert any(l["type"] == "tag" for l in data["links"])


def test_big_tag_group_does_not_explode():
    cards = [card(i, "same") for i in range(1, 101)]
    links = [l for l in graph.build_graph(DECKS, cards)["links"] if l["type"] == "tag"]
    assert len(links) <= 100 * graph.NEIGHBOURS


def test_small_tag_group_is_fully_connected():
    cards = [card(i, "same") for i in range(1, 5)]
    links = [l for l in graph.build_graph(DECKS, cards)["links"] if l["type"] == "tag"]
    assert len(links) == 6


def test_card_json_fields():
    data = graph.build_graph(DECKS, [card(1, "a, b", box=4)])
    c = data["cards"][0]
    assert c == {"id": 1, "deck_id": 1, "front": "f1", "back": "b1", "example": "",
                 "tags": ["a", "b"], "leitner_box": 4}
    assert data["decks"][0] == {"id": 1, "title": "A", "color": "#8b5cf6", "category": "x"}
    assert data["tags"] == [{"tag": "a", "count": 1}, {"tag": "b", "count": 1}]


def test_cards_of_unknown_deck_are_dropped():
    assert graph.build_graph(DECKS, [card(1, deck=99)])["cards"] == []


def test_empty():
    data = graph.build_graph([], [])
    assert data["cards"] == [] and data["links"] == [] and data["truncated"] is False


# ------------------------------------------------------------------ routes
@pytest.fixture
def stars(user):
    user.make_deck("Chem", color="#81d8d0")
    user.make_card(1, "H2O", "water", tags="basics, liquids")
    user.make_card(1, "NaCl", "salt", tags="basics")
    user.make_deck("Empty")
    user.make_deck("Hist")
    user.make_card(3, "1066", "Hastings")
    return user


def test_requires_login(client):
    assert client.get("/graph").status_code == 302
    assert client.get("/graph/data.json").status_code == 302


def test_page_renders_with_translations(stars):
    html = stars.client.get("/graph").get_data(as_text=True)
    assert "Knowledge constellation" in html and 'id="sky-canvas"' in html
    assert "graph.js" in html and "Open deck" in html     # translated strings reach the script
    stars.client.get("/lang/ru")
    assert "Созвездие знаний" in stars.client.get("/graph").get_data(as_text=True)


def test_json_has_decks_cards_and_links(stars):
    data = stars.client.get("/graph/data.json").get_json()
    assert [d["title"] for d in data["decks"]] == ["Hist", "Chem"] or \
           {d["title"] for d in data["decks"]} == {"Chem", "Hist"}      # the empty deck is left out
    assert len(data["cards"]) == 3
    assert any(l["type"] == "tag" for l in data["links"])
    assert data["truncated"] is False


def test_json_filter_by_deck(stars):
    data = stars.client.get("/graph/data.json?deck=1").get_json()
    assert [d["id"] for d in data["decks"]] == [1] and len(data["cards"]) == 2


def test_other_users_deck_is_404(stars):
    stars.logout()
    stars.register("bob@example.com", "bob", "secret123")
    assert stars.client.get("/graph/data.json?deck=1").status_code == 404
    assert stars.client.get("/graph?deck=1").status_code == 404
    assert stars.client.get("/graph/data.json").get_json()["cards"] == []


def test_deleted_cards_and_decks_are_not_in_the_graph(stars):
    stars.post("/cards/1/delete", page="/decks/1")
    stars.post("/decks/3/delete", page="/decks")
    data = stars.client.get("/graph/data.json").get_json()
    assert [c["front"] for c in data["cards"]] == ["NaCl"]
    assert [d["title"] for d in data["decks"]] == ["Chem"]


def test_card_limit_marks_truncated(app, user, monkeypatch):
    monkeypatch.setattr(graph, "MAX_CARDS", 3)
    user.make_deck("Big")
    for i in range(5):
        user.make_card(1, f"w{i}", f"t{i}")
    data = user.client.get("/graph/data.json").get_json()
    assert len(data["cards"]) == 3 and data["truncated"] is True


def test_graph_json_is_not_cached(stars):
    assert "no-store" in stars.client.get("/graph/data.json").headers["Cache-Control"]
