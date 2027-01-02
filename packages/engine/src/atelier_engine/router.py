"""Model router: tries providers in order and falls back on failure."""

import logging
import os
import time
from dataclasses import dataclass, field

from PIL import Image

from .providers import Provider, ProviderError, ProviderNotConfigured, build_provider

log = logging.getLogger(__name__)


@dataclass
class Attempt:
    provider: str
    ok: bool
    seconds: float
    error: str | None = None


@dataclass
class RouterResult:
    image: Image.Image
    provider: str
    seconds: float
    attempts: list[Attempt] = field(default_factory=list)


class NoProvidersConfigured(RuntimeError):
    """None of the requested providers has a key set."""


class AllProvidersFailed(RuntimeError):
    def __init__(self, attempts: list[Attempt]):
        self.attempts = attempts
        summary = "; ".join(f"{a.provider}: {a.error}" for a in attempts)
        super().__init__(f"All providers failed. {summary}")


class ModelRouter:
    def __init__(self, providers: list[Provider]):
        if not providers:
            raise NoProvidersConfigured("ModelRouter needs at least one provider")
        self.providers = providers

    @classmethod
    def from_env(cls) -> "ModelRouter":
        """Build from ATELIER_PROVIDERS, e.g. 'openai,seedream' (first = primary)."""
        names = [n.strip() for n in os.getenv("ATELIER_PROVIDERS", "openai").split(",") if n.strip()]
        providers = []
        for name in names:
            try:
                providers.append(build_provider(name))
            except ProviderNotConfigured as exc:
                log.warning("Skipping provider %s: %s", name, exc)
        if not providers:
            raise NoProvidersConfigured(
                f"No usable providers among {names}. Check the API keys in .env."
            )
        return cls(providers)

    @property
    def names(self) -> list[str]:
        return [p.name for p in self.providers]

    def edit(self, image: Image.Image, prompt: str, reference: Image.Image | None = None) -> RouterResult:
        attempts: list[Attempt] = []
        for provider in self.providers:
            start = time.perf_counter()
            try:
                out = provider.edit(image, prompt) if reference is None else provider.edit(image, prompt, reference)
            except ProviderError as exc:
                seconds = round(time.perf_counter() - start, 1)
                attempts.append(Attempt(provider.name, False, seconds, str(exc)))
                log.warning("Provider %s failed after %ss: %s", provider.name, seconds, exc)
                continue
            seconds = round(time.perf_counter() - start, 1)
            attempts.append(Attempt(provider.name, True, seconds))
            return RouterResult(image=out, provider=provider.name, seconds=seconds, attempts=attempts)
        raise AllProvidersFailed(attempts)
