"""9Gear Atelier design engine."""

from .designer import DesignResult, generate_design, refine_design, validate_request
from .images import InvalidImage, load_image, to_png_bytes
from .inventory import (
    CATEGORIES, Analyst, Inventory, InventoryError, Item, build_inventory_prompt, list_items,
    parse_inventory,
)
from .providers import ProviderError, ProviderNotConfigured
from .video import (
    VideoProvider, WalkthroughError, WalkthroughResult, build_walkthrough_prompt, make_walkthrough,
)
from .router import AllProvidersFailed, Attempt, ModelRouter, NoProvidersConfigured
from .styles import (
    MAX_INSTRUCTION_CHARS, MODES, InvalidInstruction, InvalidRoomType, Style, StyleNotFound,
    build_prompt, build_refine_prompt, clean_instruction, get_style, list_styles,
)

__all__ = [
    "VideoProvider", "WalkthroughError", "WalkthroughResult", "build_walkthrough_prompt",
    "make_walkthrough",
    "Analyst", "CATEGORIES", "Inventory", "InventoryError", "Item", "build_inventory_prompt",
    "list_items", "parse_inventory",
    "AllProvidersFailed", "Attempt", "DesignResult", "InvalidImage", "InvalidInstruction",
    "InvalidRoomType", "MAX_INSTRUCTION_CHARS", "build_refine_prompt", "clean_instruction",
    "refine_design",
    "MODES", "ModelRouter", "NoProvidersConfigured", "ProviderError", "ProviderNotConfigured",
    "Style", "StyleNotFound", "build_prompt", "generate_design", "get_style", "list_styles",
    "load_image", "to_png_bytes", "validate_request",
]
