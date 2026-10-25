import pytest
from conftest import FakeProvider

from atelier_engine import (
    AllProvidersFailed, InvalidImage, ModelRouter, NoProvidersConfigured, StyleNotFound,
    generate_design,
)


def test_primary_provider_used_when_healthy(photo):
    primary, backup = FakeProvider("primary"), FakeProvider("backup")
    result = generate_design(photo, "interior", "modern", "bedroom", ModelRouter([primary, backup]))
    assert result.provider == "primary"
    assert backup.calls == []
    assert result.image.size == result.original.size


def test_falls_back_when_primary_fails(photo):
    primary, backup = FakeProvider("primary", fail=True), FakeProvider("backup")
    result = generate_design(photo, "event", "wedding_classic_gold", None, ModelRouter([primary, backup]))
    assert result.provider == "backup"
    assert [a.ok for a in result.attempts] == [False, True]


def test_all_failing_raises_with_attempts(photo):
    router = ModelRouter([FakeProvider("a", fail=True), FakeProvider("b", fail=True)])
    with pytest.raises(AllProvidersFailed) as err:
        generate_design(photo, "interior", "modern", "kitchen", router)
    assert len(err.value.attempts) == 2


def test_bad_input_fails_before_any_model_call(photo):
    provider = FakeProvider()
    router = ModelRouter([provider])
    with pytest.raises(StyleNotFound):
        generate_design(photo, "interior", "spaceship", "bedroom", router)
    with pytest.raises(InvalidImage):
        generate_design(b"junk", "interior", "modern", "bedroom", router)
    assert provider.calls == []


def test_router_needs_a_provider():
    with pytest.raises(NoProvidersConfigured):
        ModelRouter([])


def test_from_env_skips_unconfigured(monkeypatch):
    monkeypatch.setenv("ATELIER_PROVIDERS", "openai,seedream")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("FAL_KEY", raising=False)
    with pytest.raises(NoProvidersConfigured):
        ModelRouter.from_env()


def test_refine_edits_the_current_design():
    from PIL import Image
    from atelier_engine import refine_design
    provider = FakeProvider("primary")
    current = Image.new("RGB", (640, 480), (1, 2, 3))
    result = refine_design(current, "add a chandelier", "interior", "classical", "dining room",
                           ModelRouter([provider]))
    assert result.instruction == "add a chandelier"
    assert result.original is current
    assert "add a chandelier" in provider.calls[0]
    assert "dining room" in provider.calls[0]


def test_two_options_are_generated_with_different_prompts(photo):
    from atelier_engine import generate_designs
    provider = FakeProvider("primary")
    batch = generate_designs(photo, "interior", "japandi", "bedroom", ModelRouter([provider]),
                             count=2, palette="sage_cream")
    assert [d.variant for d in batch.designs] == [1, 2]
    assert len(provider.calls) == 2
    assert provider.calls[0] != provider.calls[1]
    assert all(d.palette == "Sage and cream" for d in batch.designs)


def test_partial_failure_keeps_successful_options(photo):
    from atelier_engine import generate_designs

    class Flaky(FakeProvider):
        def edit(self, image, prompt):
            if "clearly different take" in prompt:
                from atelier_engine.providers import ProviderError
                raise ProviderError("busy")
            return super().edit(image, prompt)

    batch = generate_designs(photo, "event", "owambe_vibrant", None, ModelRouter([Flaky("flaky")]), count=2)
    assert len(batch.designs) == 1 and len(batch.failed) == 1


def test_option_count_and_palette_checked_before_spending(photo):
    from atelier_engine import InvalidPalette, InvalidVariations, generate_designs
    provider = FakeProvider()
    with pytest.raises(InvalidVariations):
        generate_designs(photo, "interior", "modern", "bedroom", ModelRouter([provider]), count=4)
    with pytest.raises(InvalidPalette):
        generate_designs(photo, "interior", "modern", "bedroom", ModelRouter([provider]),
                         palette="custom", colours="not-a-colour")
    assert provider.calls == []
