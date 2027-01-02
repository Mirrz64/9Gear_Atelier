import pytest

from atelier_engine import (
    InvalidQuote, InvalidStudio, PriceItem, Studio, clean_studio, compute_totals, draft_quote,
    finalise_quote, match_price,
)

PRICES = [
    PriceItem("Chiavari chair", 3.5, "each"),
    PriceItem("Ceiling draping", 15, "per metre"),
    PriceItem("Table lamp", 25, "each"),
    PriceItem("Round table with linen", 12, "per table"),
]


@pytest.mark.parametrize("item,expected", [
    ("Gold chiavari chairs", "Chiavari chair"),
    ("White ceiling draping", "Ceiling draping"),
    ("Brass table lamp", "Table lamp"),
    ("Round tables", "Round table with linen"),
])
def test_items_match_price_list(item, expected):
    assert match_price(item, PRICES).name == expected


def test_unrelated_items_do_not_match():
    assert match_price("Persian rug", PRICES) is None
    assert match_price("Chair", []) is None


def test_totals_are_correct():
    lines = [{"quantity": 60, "unit_price": 3.5}, {"quantity": 20, "unit_price": 15}]
    t = compute_totals(lines, markup=20, vat=20, deposit=50)
    assert t["subtotal"] == 510.0
    assert t["markup_amount"] == 102.0
    assert t["vat_amount"] == 122.4
    assert t["total"] == 734.4
    assert t["deposit_amount"] == 367.2 and t["balance"] == 367.2


def test_draft_quote_prices_from_list():
    studio = Studio(currency="NGN", markup_percent=10, deposit_percent=70, price_list=PRICES)
    items = [{"name": "Gold chiavari chair", "category": "Seating", "quantity": 100},
             {"name": "Floral arch", "category": "Florals", "quantity": 1}]
    q = draft_quote(items, studio)
    assert q["currency"] == "NGN"
    chair, arch = q["lines"]
    assert chair["unit_price"] == 3.5 and chair["priced_from"] == "Chiavari chair"
    assert arch["unit_price"] == 0 and arch["priced_from"] is None
    assert q["totals"]["subtotal"] == 350.0 and q["totals"]["total"] == 385.0
    assert q["deposit_percent"] == 70


def test_edited_quote_is_recalculated_not_trusted():
    q = finalise_quote({"lines": [{"name": "Chair", "quantity": 10, "unit_price": 2, "line_total": 9999}],
                        "markup_percent": 0, "vat_percent": 0, "deposit_percent": 50}, "GBP")
    assert q["lines"][0]["line_total"] == 20 and q["totals"]["total"] == 20


@pytest.mark.parametrize("bad", [
    {"lines": [{"name": "Chair", "quantity": -1, "unit_price": 2}]},
    {"lines": [{"name": "Chair", "quantity": 1, "unit_price": "lots"}]},
    {"lines": [{"name": "Chair", "quantity": 1, "unit_price": 2}], "vat_percent": 150},
    {"lines": "not a list"},
])
def test_bad_quotes_rejected(bad):
    with pytest.raises(InvalidQuote):
        finalise_quote(bad, "GBP")


def test_studio_is_cleaned():
    s = clean_studio({"business_name": "  Bloom   Events ", "currency": "ngn", "brand_colour": "#7b1e3a",
                      "price_list": [{"name": "Chair", "price": "3"}, {"name": ""}, {"name": "Arch", "price": 50, "unit": "weird"}]})
    assert s.business_name == "Bloom Events" and s.currency == "NGN" and s.brand_colour == "#7B1E3A"
    assert [p.name for p in s.price_list] == ["Chair", "Arch"]
    assert s.price_list[1].unit == "each"


@pytest.mark.parametrize("bad", [{"currency": "XYZ"}, {"brand_colour": "red"}, {"markup_percent": -5},
                                 {"price_list": [{"name": "Chair", "price": -2}]}])
def test_bad_studio_rejected(bad):
    with pytest.raises(InvalidStudio):
        clean_studio(bad)


def test_suppliers_flow_from_the_price_list_into_quote_lines():
    from atelier_engine import clean_studio, draft_quote, finalise_quote

    studio = clean_studio({"price_list": [{"name": "Chiavari chair", "price": 2.5, "unit": "each", "supplier": "  Lagos Hire Co  "}]})
    assert studio.price_list[0].supplier == "Lagos Hire Co"
    quote = draft_quote([{"name": "Gold chiavari chair", "category": "Seating", "quantity": 100}], studio)
    assert quote["lines"][0]["supplier"] == "Lagos Hire Co"
    assert finalise_quote({"lines": [{"name": "Vase", "quantity": 2, "unit_price": 5, "supplier": "Florist"}]}, "GBP")["lines"][0]["supplier"] == "Florist"


def test_the_decor_list_prompt_offers_the_catalogue_names_only_when_there_are_some():
    from atelier_engine.inventory import build_inventory_prompt

    assert "Chiavari chair" in build_inventory_prompt("event", "hall", ["Chiavari chair", "  Chiavari   chair ", ""])
    assert "catalogue" not in build_inventory_prompt("event", "hall")


def test_costs_carry_into_quotes_and_are_hidden_from_clients():
    from atelier_engine import clean_studio, client_view, draft_quote

    studio = clean_studio({"price_list": [
        {"name": "Chair", "price": 5, "cost": 0, "supplier": "Acme"},
        {"name": "Table", "price": 20, "cost": ""},
    ]})
    quote = draft_quote([{"name": "Chair", "quantity": 2}, {"name": "Table"}], studio)
    assert [line["unit_cost"] for line in quote["lines"]] == [0, None]
    seen = client_view(quote)
    assert all("unit_cost" not in l and "supplier" not in l for l in seen["lines"])
    assert quote["lines"][0]["unit_cost"] == 0  # the saved quote is untouched
