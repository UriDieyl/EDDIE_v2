"""Nạp font Montserrat động vào tiến trình Windows (không cần cài sẵn vào C:\\Windows\\Fonts)."""

import ctypes
import os
from typing import Tuple

from core.config_manager import get_resource_path

FR_PRIVATE = 0x10
_LOADED = False


def ensure_montserrat_loaded() -> str:
    global _LOADED
    if not _LOADED and os.name == "nt":
        fonts_dir = get_resource_path("assets/fonts")
        if fonts_dir.exists():
            try:
                gdi32 = ctypes.windll.gdi32
                for ttf in fonts_dir.glob("Montserrat*.ttf"):
                    gdi32.AddFontResourceExW(str(ttf), FR_PRIVATE, 0)
            except Exception:
                pass
        _LOADED = True
    return "Montserrat"


def ui_font(size: int = 13, weight: str = "normal") -> Tuple[str, int, str]:
    family = ensure_montserrat_loaded()
    return (family, size, weight)
