"""Cross-platform font discovery and caching for crisp editorial/broadcast typography."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

# Candidate static TTF paths ordered by typographic quality
_FONT_CANDIDATES: dict[tuple[str, str], list[str]] = {
    ("serif", "bold"): [
        "/usr/share/fonts/truetype/sand-box/google/IBM Plex Serif/IBMPlexSerif-Bold.ttf",
        "/usr/share/fonts/truetype/sand-box/custom/Source Serif Pro/SourceSerifPro-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
    ],
    ("serif", "semibold"): [
        "/usr/share/fonts/truetype/sand-box/google/IBM Plex Serif/IBMPlexSerif-SemiBold.ttf",
        "/usr/share/fonts/truetype/sand-box/custom/Source Serif Pro/SourceSerifPro-Semibold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    ],
    ("serif", "regular"): [
        "/usr/share/fonts/truetype/sand-box/google/IBM Plex Serif/IBMPlexSerif-Regular.ttf",
        "/usr/share/fonts/truetype/sand-box/custom/Source Serif Pro/SourceSerifPro-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    ],
    ("sans", "black"): [
        "/usr/share/fonts/truetype/sand-box/custom/Source Sans Pro/SourceSansPro-Black.ttf",
        "/usr/share/fonts/truetype/sand-box/custom/Source Sans Pro/SourceSansPro-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
    ("sans", "bold"): [
        "/usr/share/fonts/truetype/sand-box/custom/Source Sans Pro/SourceSansPro-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    ],
    ("sans", "semibold"): [
        "/usr/share/fonts/truetype/sand-box/custom/Source Sans Pro/SourceSansPro-Semibold.ttf",
        "/usr/share/fonts/truetype/sand-box/custom/Source Sans Pro/SourceSansPro-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
    ("sans", "regular"): [
        "/usr/share/fonts/truetype/sand-box/custom/Source Sans Pro/SourceSansPro-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
    ],
    ("display", "bold"): [
        "/usr/share/fonts/truetype/sand-box/custom/Source Sans Pro/SourceSansPro-Black.ttf",
        "/usr/share/fonts/truetype/sand-box/custom/Source Sans Pro/SourceSansPro-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
    ("display", "semibold"): [
        "/usr/share/fonts/truetype/sand-box/custom/Source Sans Pro/SourceSansPro-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
    ("display", "regular"): [
        "/usr/share/fonts/truetype/sand-box/custom/Source Sans Pro/SourceSansPro-Semibold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ],
    ("mono", "bold"): [
        "/usr/share/fonts/truetype/sand-box/google/IBM Plex Mono/IBMPlexMono-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    ],
    ("mono", "semibold"): [
        "/usr/share/fonts/truetype/sand-box/google/IBM Plex Mono/IBMPlexMono-SemiBold.ttf",
        "/usr/share/fonts/truetype/sand-box/google/IBM Plex Mono/IBMPlexMono-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    ],
    ("mono", "regular"): [
        "/usr/share/fonts/truetype/sand-box/google/IBM Plex Mono/IBMPlexMono-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    ],
    ("cjk", "bold"): [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
    ("cjk", "regular"): [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ],
}


def has_cjk(text: str) -> bool:
    return any("\u3000" <= ch <= "\u9fff" or "\uf900" <= ch <= "\ufaff" or "\uff00" <= ch <= "\uffef" for ch in text)


@lru_cache(maxsize=64)
def resolve_font_path(role: str, weight: str = "regular") -> str | None:
    candidates = _FONT_CANDIDATES.get((role, weight)) or _FONT_CANDIDATES.get((role, "regular")) or []
    for path in candidates:
        if Path(path).is_file():
            return path
    # Ultimate fallback
    for fallback in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        if Path(fallback).is_file():
            return fallback
    return None


@lru_cache(maxsize=256)
def load_font(role: str, size: int, weight: str = "regular", text: str = "") -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    effective_role = "cjk" if (text and has_cjk(text)) else role
    effective_weight = "bold" if (effective_role == "cjk" and weight in ("bold", "semibold", "black")) else weight
    path = resolve_font_path(effective_role, effective_weight)
    if path is not None:
        return ImageFont.truetype(path, max(8, int(size)))
    return ImageFont.load_default()
