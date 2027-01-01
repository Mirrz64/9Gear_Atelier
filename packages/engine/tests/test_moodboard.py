from PIL import Image

from atelier_engine import palette_from_text, render_moodboard


def test_colours_are_found_once_in_order_and_capped():
    found = palette_from_text("Calm: #1f2a44, #C8A55A and again #1F2A44, #111111 #222222 #333333 #444444 #555555",
                              name_for=lambda h: f"name {h}")
    assert found[0] == ("name #1F2A44", "#1F2A44") and found[1][1] == "#C8A55A"
    assert len(found) == 6 and len({h for _, h in found}) == 6
    assert palette_from_text("no colours here") == []


def test_a_board_is_a_pdf_and_survives_long_or_missing_content():
    picture = Image.new("RGB", (900, 600), "#A0522D")
    pdf = render_moodboard(picture, "A very long title " * 8, "subtitle " * 20, [("Sand", "#C2B280"), ("Sea", "#1F6F8B")],
                           ["Three seat sofa"] * 30, studio="Atelier & Co", brand="not-a-colour")
    assert pdf.startswith(b"%PDF") and len(pdf) > 5000
    assert render_moodboard(picture, "Plain").startswith(b"%PDF")  # nothing optional supplied
