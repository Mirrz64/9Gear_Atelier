import json

import pytest
from PIL import Image

from atelier_engine import InventoryError, build_inventory_prompt, list_items, parse_inventory


class FakeAnalyst:
    name = "fake"

    def __init__(self, reply):
        self.reply = reply
        self.sizes = []

    def describe(self, image, prompt):
        self.sizes.append(image.size)
        return self.reply


GOOD = {
    "summary": "A warm traditional sitting room.",
    "items": [
        {"category": "Lighting", "name": "brass table lamp", "quantity": 2, "details": "pleated shade", "size": "null"},
        {"category": "furniture", "name": "Chintz armchair", "quantity": "1", "details": "floral", "size": "80 x 85 cm"},
        {"category": "Spaceships", "name": "Mystery object", "quantity": 1},
    ],
}


def test_good_answer_is_tidied_and_sorted():
    inv = parse_inventory(json.dumps(GOOD), "interior")
    assert [i.category for i in inv.items] == ["Furniture", "Lighting", "Other"]
    lamp = inv.items[1]
    assert lamp.name == "Brass table lamp" and lamp.quantity == 2 and lamp.size is None
    assert inv.items[0].quantity == 1 and inv.items[0].size == "80 x 85 cm"


def test_fenced_json_is_accepted():
    inv = parse_inventory("Here you go:\n```json\n" + json.dumps(GOOD) + "\n```", "interior")
    assert len(inv.items) == 3


@pytest.mark.parametrize("raw", ["not json", "{}", '{"items": []}', '{"items": [{"name": ""}]}'])
def test_unusable_answers_raise(raw):
    with pytest.raises(InventoryError):
        parse_inventory(raw, "interior")


def test_quantities_are_clamped():
    raw = {"items": [{"name": "Chair", "quantity": -4}, {"name": "Napkin", "quantity": 99999},
                     {"name": "Vase", "quantity": "lots"}]}
    assert [i.quantity for i in parse_inventory(raw, "event").items] == [1, 1000, 1]


def test_event_categories_are_used():
    raw = {"items": [{"category": "Seating", "name": "Gold chiavari chair", "quantity": 60}]}
    assert parse_inventory(raw, "event").items[0].category == "Seating"
    assert "Seating" in build_inventory_prompt("event", "room")
    assert "event venue" in build_inventory_prompt("event", "room")


def test_list_items_downscales_before_sending():
    analyst = FakeAnalyst(json.dumps(GOOD))
    inv = list_items(Image.new("RGB", (2048, 1536)), "interior", "living room", analyst)
    assert max(analyst.sizes[0]) == 1024
    assert inv.summary.startswith("A warm")
