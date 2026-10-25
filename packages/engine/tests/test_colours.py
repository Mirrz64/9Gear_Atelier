import pytest

from atelier_engine import InvalidPalette, PRESETS, build_prompt, list_groups, list_styles, palette_instruction
from atelier_engine.colours import colour_name, parse_custom


def test_auto_palette_lets_the_model_choose():
    line, label = palette_instruction("auto")
    assert "suits this style" in line and label == "Auto colours"
    assert palette_instruction(None)[1] == "Auto colours"


def test_preset_palette_names_its_colours():
    line, label = palette_instruction("navy_gold")
    assert label == "Navy and gold"
    assert "navy (#1F2A44)" in line and "gold (#C8A55A)" in line


def test_custom_palette_is_cleaned_and_named():
    line, label = palette_instruction("custom", " 1f2a44, #c8a55a ,1F2A44")
    assert label == "Custom: #1F2A44, #C8A55A"
    assert "navy (#1F2A44)" in line and "gold (#C8A55A)" in line


@pytest.mark.parametrize("colours", ["", "red", "#12345", "#111111,#222222,#333333,#444444"])
def test_bad_custom_colours_rejected(colours):
    with pytest.raises(InvalidPalette):
        palette_instruction("custom", colours)


def test_unknown_preset_rejected():
    with pytest.raises(InvalidPalette):
        palette_instruction("rainbow_unicorn")


def test_colour_names_are_sensible():
    assert colour_name("#FFFFFF") == "white"
    assert colour_name("#1E5B45") == "emerald green"
    assert parse_custom(["#abcdef"]) == ["#ABCDEF"]


def test_every_preset_has_three_colours():
    assert len(PRESETS) >= 10
    assert all(len(p.colours) == 3 for p in PRESETS.values())


def test_library_is_bigger_and_grouped():
    interior, event = list_styles("interior"), list_styles("event")
    assert len(interior) >= 20 and len(event) >= 12
    for mode, styles in (("interior", interior), ("event", event)):
        groups = set(list_groups(mode))
        assert all(s.group in groups for s in styles)


def test_prompt_includes_palette_and_variation_without_blank_lines():
    line, _ = palette_instruction("emerald_brass")
    first = build_prompt("interior", "art_deco", "living room", line, 0)
    second = build_prompt("interior", "art_deco", "living room", line, 1)
    assert "emerald green (#1E5B45)" in first
    assert "clearly different take" not in first
    assert "clearly different take" in second
    assert "\n\n" not in first
