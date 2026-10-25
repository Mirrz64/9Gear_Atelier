from .base import Provider, ProviderError, ProviderNotConfigured
from .fal_provider import SeedreamProvider
from .gemini_provider import GeminiProvider
from .fal_video import FalVideoProvider
from .openai_analyst import OpenAIAnalyst
from .openai_provider import OpenAIProvider

REGISTRY = {
    "openai": OpenAIProvider,
    "gemini": GeminiProvider,
    "seedream": SeedreamProvider,
}


def build_provider(name: str) -> Provider:
    try:
        return REGISTRY[name]()
    except KeyError:
        raise ProviderNotConfigured(f"Unknown provider '{name}'. Options: {', '.join(REGISTRY)}")


__all__ = [
    "Provider", "ProviderError", "ProviderNotConfigured", "REGISTRY", "build_provider",
    "OpenAIProvider", "GeminiProvider", "SeedreamProvider", "OpenAIAnalyst", "FalVideoProvider",
]
