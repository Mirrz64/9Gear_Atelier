import pytest

from atelier_engine import InvalidExtras, list_extras, parse_extras
from atelier_engine.extras import extras_instruction


def test_extras_are_checked_deduplicated_and_limited_by_mode():
    assert parse_extras("fairy_lights, curtains ,fairy_lights", "interior") == ["fairy_lights", "curtains"]
    assert parse_extras("", "event") == [] and parse_extras(None, "event") == []
    with pytest.raises(InvalidExtras):
        parse_extras("curtains", "event")          # curtains are an interior add-on
    with pytest.raises(InvalidExtras):
        parse_extras("disco_ball", "interior")
    with pytest.raises(InvalidExtras):
        parse_extras(["fairy_lights", "candles", "chandeliers", "wall_drapes", "ceiling_drapes", "backdrop", "florals"], "event")


def test_the_prompt_sentence_comes_only_from_the_fixed_list():
    assert "fairy lights" in extras_instruction(["fairy_lights"]).lower()
    assert extras_instruction(["not-real"]) == ""
    assert {e.group for e in list_extras("event")} >= {"Lighting", "Drapery"}


def test_generate_designs_adds_the_add_ons_to_the_prompt():
    from PIL import Image

    from atelier_engine import ModelRouter
    from atelier_engine.designer import generate_designs
    from atelier_engine.images import to_png_bytes

    class Provider:
        name = "p"
        prompts = []

        def edit(self, image, prompt):
            self.prompts.append(prompt)
            return image

    provider = Provider()
    png = to_png_bytes(Image.new("RGB", (64, 64)))
    generate_designs(png, "event", "wedding_classic_gold", None, ModelRouter([provider]), count=1, extras="fairy_lights")
    assert "fairy lights" in provider.prompts[0].lower()
