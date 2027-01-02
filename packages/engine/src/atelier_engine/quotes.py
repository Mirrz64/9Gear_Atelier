"""Studio settings, price lists and quotes: turning a decor list into money."""

import re
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher

CURRENCIES = ("GBP", "NGN", "USD", "EUR")
UNITS = ("each", "per metre", "per set", "per table", "per hour", "flat fee")
MAX_PRICE_ITEMS = 300
MAX_QUOTE_LINES = 120
_STOP = {"and", "with", "the", "a", "of", "for", "in", "on", "set", "x"}
_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


class InvalidStudio(ValueError):
    """Studio settings or price list contain something unusable."""


class InvalidQuote(ValueError):
    """Quote contains something unusable."""


def _text(value: object, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def _number(value: object, field_name: str, error: type[ValueError], hi: float = 1e9) -> float:
    try:
        n = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise error(f"{field_name} must be a number.")
    if n != n or n < 0 or n > hi:  # n != n catches NaN
        raise error(f"{field_name} must be between 0 and {hi:g}.")
    return round(n, 2)


@dataclass
class PriceItem:
    name: str
    price: float
    unit: str = "each"
    supplier: str = ""
    cost: float | None = None  # what the studio pays per unit; never shown to clients


def _cost(value: object, field_name: str, error: type[ValueError]) -> float | None:
    """A blank cost means "not known", which is different from costing nothing."""
    return None if value is None or value == "" else _number(value, field_name, error)


@dataclass
class Studio:
    label: str = ""  # the studio's name inside the app; clients see business_name
    business_name: str = "Your studio"
    tagline: str = ""
    email: str = ""
    phone: str = ""
    website: str = ""
    footer_note: str = ""
    brand_colour: str = "#A57F35"
    currency: str = "GBP"
    markup_percent: float = 0.0
    vat_percent: float = 0.0
    deposit_percent: float = 50.0
    terms: str = "A deposit secures your date. The balance is due before the event or installation."
    has_logo: bool = False
    price_list: list[PriceItem] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def clean_studio(data: dict, has_logo: bool = False) -> Studio:
    currency = _text(data.get("currency", "GBP"), 3).upper()
    if currency not in CURRENCIES:
        raise InvalidStudio(f"Currency must be one of {', '.join(CURRENCIES)}.")
    colour = _text(data.get("brand_colour", "#A57F35"), 7)
    if not _HEX.match(colour):
        raise InvalidStudio("Brand colour must look like #A57F35.")
    raw_list = data.get("price_list") or []
    if not isinstance(raw_list, list) or len(raw_list) > MAX_PRICE_ITEMS:
        raise InvalidStudio(f"The price list can hold up to {MAX_PRICE_ITEMS} items.")
    items: list[PriceItem] = []
    for entry in raw_list:
        if not isinstance(entry, dict):
            continue
        name = _text(entry.get("name"), 80)
        if not name:
            continue
        unit = _text(entry.get("unit", "each"), 20) or "each"
        items.append(PriceItem(name=name, price=_number(entry.get("price", 0), f"Price for {name}", InvalidStudio),
                               unit=unit if unit in UNITS else "each", supplier=_text(entry.get("supplier"), 60),
                               cost=_cost(entry.get("cost"), f"Cost for {name}", InvalidStudio)))
    return Studio(
        label=_text(data.get("label"), 60),
        business_name=_text(data.get("business_name"), 80) or "Your studio",
        tagline=_text(data.get("tagline"), 120),
        email=_text(data.get("email"), 120),
        phone=_text(data.get("phone"), 40),
        website=_text(data.get("website"), 120),
        footer_note=_text(data.get("footer_note"), 200),
        brand_colour=colour.upper(),
        currency=currency,
        markup_percent=_number(data.get("markup_percent", 0), "Markup", InvalidStudio, 500),
        vat_percent=_number(data.get("vat_percent", 0), "VAT", InvalidStudio, 100),
        deposit_percent=_number(data.get("deposit_percent", 50), "Deposit", InvalidStudio, 100),
        terms=" ".join(str(data.get("terms") or "").split())[:1200],
        has_logo=has_logo,
        price_list=items,
    )


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words if w not in _STOP}


def match_price(item_name: str, price_list: list[PriceItem]) -> PriceItem | None:
    """Find the price-list entry that best matches a decor-list item, e.g.
    'Gold chiavari chair' -> 'Chiavari chair'. Returns None when nothing is close enough."""
    wanted = _tokens(item_name)
    best, best_score = None, 0.0
    for entry in price_list:
        have = _tokens(entry.name)
        if not have:
            continue
        overlap = len(wanted & have) / len(have)
        ratio = SequenceMatcher(None, item_name.lower(), entry.name.lower()).ratio()
        score = max(ratio, overlap * 0.9)
        if score > best_score:
            best, best_score = entry, score
    return best if best_score >= 0.6 else None


def compute_totals(lines: list[dict], markup: float, vat: float, deposit: float) -> dict:
    subtotal = round(sum(l["quantity"] * l["unit_price"] for l in lines), 2)
    markup_amount = round(subtotal * markup / 100, 2)
    vat_amount = round((subtotal + markup_amount) * vat / 100, 2)
    total = round(subtotal + markup_amount + vat_amount, 2)
    deposit_amount = round(total * deposit / 100, 2)
    return {
        "subtotal": subtotal,
        "markup_amount": markup_amount,
        "vat_amount": vat_amount,
        "total": total,
        "deposit_amount": deposit_amount,
        "balance": round(total - deposit_amount, 2),
    }


def client_view(quote: dict) -> dict:
    """The quote as a client may see it: no costs and no suppliers."""
    private = {"unit_cost", "supplier"}
    return {**quote, "lines": [{k: v for k, v in line.items() if k not in private} for line in quote.get("lines", [])]}


def draft_quote(items: list[dict], studio: Studio) -> dict:
    """First version of a quote from a decor list, priced from the studio's price list."""
    lines = []
    for item in items[:MAX_QUOTE_LINES]:
        match = match_price(item.get("name", ""), studio.price_list)
        lines.append({
            "name": _text(item.get("name"), 80),
            "category": _text(item.get("category"), 40),
            "quantity": max(1, int(item.get("quantity") or 1)),
            "unit": match.unit if match else "each",
            "unit_price": match.price if match else 0.0,
            "priced_from": match.name if match else None,
            "supplier": match.supplier if match else "",
            "unit_cost": match.cost if match else None,
        })
    return finalise_quote({
        "client_name": "", "event_date": "", "notes": "",
        "markup_percent": studio.markup_percent, "vat_percent": studio.vat_percent,
        "deposit_percent": studio.deposit_percent, "lines": lines,
    }, studio.currency)


def finalise_quote(data: dict, currency: str) -> dict:
    """Validate an edited quote and recalculate every total on the server."""
    raw = data.get("lines")
    if not isinstance(raw, list) or len(raw) > MAX_QUOTE_LINES:
        raise InvalidQuote(f"A quote can have up to {MAX_QUOTE_LINES} lines.")
    lines = []
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        name = _text(entry.get("name"), 80)
        if not name:
            continue
        quantity = _number(entry.get("quantity", 1), f"Quantity for {name}", InvalidQuote, 100_000)
        unit = _text(entry.get("unit", "each"), 20)
        line = {
            "name": name,
            "category": _text(entry.get("category"), 40),
            "quantity": int(quantity) if quantity == int(quantity) else quantity,
            "unit": unit if unit in UNITS else "each",
            "unit_price": _number(entry.get("unit_price", 0), f"Price for {name}", InvalidQuote),
            "priced_from": _text(entry.get("priced_from"), 80) or None,
            "supplier": _text(entry.get("supplier"), 60),
            "unit_cost": _cost(entry.get("unit_cost"), f"Cost for {name}", InvalidQuote),
        }
        line["line_total"] = round(line["quantity"] * line["unit_price"], 2)
        lines.append(line)
    markup = _number(data.get("markup_percent", 0), "Markup", InvalidQuote, 500)
    vat = _number(data.get("vat_percent", 0), "VAT", InvalidQuote, 100)
    deposit = _number(data.get("deposit_percent", 0), "Deposit", InvalidQuote, 100)
    return {
        "currency": currency,
        "client_name": _text(data.get("client_name"), 80),
        "event_date": _text(data.get("event_date"), 40),
        "notes": " ".join(str(data.get("notes") or "").split())[:1200],
        "markup_percent": markup,
        "vat_percent": vat,
        "deposit_percent": deposit,
        "lines": lines,
        "totals": compute_totals(lines, markup, vat, deposit),
    }
