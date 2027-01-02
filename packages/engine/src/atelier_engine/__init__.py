"""9Gear Atelier design engine."""

from .colours import (
    AUTO, CUSTOM, PRESETS, InvalidPalette, Palette, extract_palette, list_palettes, palette_instruction,
)
from .reel import ReelError, render_reel
from .quotes import (
    CURRENCIES, UNITS, InvalidQuote, InvalidStudio, PriceItem, Studio, clean_studio, compute_totals,
    client_view, draft_quote, finalise_quote, match_price,
)
from .designer import (
    DesignBatch, DesignResult, InvalidVariations, check_variations, generate_design, generate_designs,
    refine_design, validate_request,
)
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
    MAX_VARIATIONS, build_prompt, build_refine_prompt, clean_instruction, get_style, list_groups,
    list_styles,
)

__all__ = [
    "CURRENCIES", "UNITS", "InvalidQuote", "InvalidStudio", "PriceItem", "Studio", "clean_studio",
    "compute_totals", "client_view", "draft_quote", "finalise_quote", "match_price",
    "ReelError", "extract_palette", "render_reel",
    "AUTO", "CUSTOM", "DesignBatch", "InvalidPalette", "InvalidVariations", "MAX_VARIATIONS",
    "PRESETS", "Palette", "check_variations", "generate_designs", "list_groups", "list_palettes",
    "palette_instruction",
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

from .floorplan import (  # noqa: E402
    FURNITURE_TYPES, KINDS as ROOM_KINDS, Door, FloorplanError, Furniture, Layout, Room, Window,
    build_floorplan_prompt, clean_layout, guess_kind, parse_floorplan, read_floorplan,
)

from .furnishing import Furnishing, Issue, check_layout, check_room, door_openings, door_spots, furnish_from_design, furnish_room  # noqa: E402

from .topdown import StyledRoom, render_topdown, style_room  # noqa: E402

__all__ += ["Furnishing", "Issue", "check_layout", "check_room", "door_openings", "door_spots", "furnish_from_design", "furnish_room",
            "StyledRoom", "render_topdown", "style_room"]

__all__ += [
    "FURNITURE_TYPES", "ROOM_KINDS", "Door", "FloorplanError", "Furniture", "Layout", "Room", "Window",
    "build_floorplan_prompt", "clean_layout", "guess_kind", "parse_floorplan", "read_floorplan",
]

from .moodboard import palette_from_text, render_moodboard  # noqa: E402

__all__ += ["palette_from_text", "render_moodboard"]

from .eventlayout import ARRANGEMENTS as EVENT_ARRANGEMENTS, EventPlan, plan_event_room  # noqa: E402

__all__ += ["EVENT_ARRANGEMENTS", "EventPlan", "plan_event_room"]

from .extras import EXTRAS, InvalidExtras, list_extras, parse_extras  # noqa: E402

__all__ += ["EXTRAS", "InvalidExtras", "list_extras", "parse_extras"]

from .tour import MAX_STOPS as TOUR_MAX_STOPS, TourError, TourStop, render_tour  # noqa: E402

__all__ += ["TOUR_MAX_STOPS", "TourError", "TourStop", "render_tour"]
