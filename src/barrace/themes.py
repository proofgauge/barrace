"""Editorial and broadcast visual themes for barrace."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Theme:
    """Complete visual specification for a broadcast/editorial bar-chart race."""

    name: str
    display_name: str
    description: str
    background: str
    surface: str
    text_primary: str
    text_secondary: str
    text_muted: str
    accent: str
    accent_text: str
    grid_color: str
    axis_color: str
    watermark_color: str
    watermark_alpha: int  # 0..255
    milestone_bg: str
    milestone_border: str
    milestone_text: str
    milestone_subtext: str
    palette: tuple[str, ...]
    title_font_role: str  # "serif" | "sans" | "mono" | "display"
    label_font_role: str  # "sans" | "mono"
    value_font_role: str  # "mono" | "sans"
    bar_radius: int
    top_rule_style: str  # "ft-bar" | "economist-tag" | "bloomberg-header" | "vox-highlight"
    dark_mode: bool


THEMES: dict[str, Theme] = {
    "ft-salmon": Theme(
        name="ft-salmon",
        display_name="FT Salmon",
        description="Financial Times editorial pink paper with claret rule and serif headlines.",
        background="#FFF1E5",
        surface="#F6E4D4",
        text_primary="#262A33",
        text_secondary="#4E4A47",
        text_muted="#7A736D",
        accent="#990F3D",
        accent_text="#FFFFFF",
        grid_color="#DCC9B8",
        axis_color="#8C7B6E",
        watermark_color="#990F3D",
        watermark_alpha=34,
        milestone_bg="#FCE8D8",
        milestone_border="#990F3D",
        milestone_text="#262A33",
        milestone_subtext="#594F48",
        palette=(
            "#0D7680",  # FT teal
            "#990F3D",  # FT claret
            "#0F5499",  # Oxford blue
            "#CC5500",  # Burnt mandarin
            "#593380",  # Deep plum
            "#1E7A4C",  # Forest green
            "#A86400",  # Warm ochre
            "#B33951",  # Rose claret
        ),
        title_font_role="serif",
        label_font_role="sans",
        value_font_role="mono",
        bar_radius=3,
        top_rule_style="ft-bar",
        dark_mode=False,
    ),
    "economist-red": Theme(
        name="economist-red",
        display_name="Economist Red",
        description="Clean print-editorial white canvas with iconic red top bar and crisp data ink.",
        background="#F8F8F6",
        surface="#EFEFEC",
        text_primary="#121212",
        text_secondary="#4A4A4A",
        text_muted="#767676",
        accent="#E3120B",
        accent_text="#FFFFFF",
        grid_color="#D9D9D4",
        axis_color="#666666",
        watermark_color="#121212",
        watermark_alpha=24,
        milestone_bg="#FFFFFF",
        milestone_border="#E3120B",
        milestone_text="#121212",
        milestone_subtext="#525252",
        palette=(
            "#076FA1",  # Economist blue
            "#E3120B",  # Economist red
            "#2EA8B8",  # Bright cyan
            "#008573",  # Deep teal
            "#6B4E9B",  # Muted violet
            "#D97706",  # Warm amber
            "#3B5166",  # Slate navy
            "#B8336A",  # Editorial berry
        ),
        title_font_role="serif",
        label_font_role="sans",
        value_font_role="mono",
        bar_radius=2,
        top_rule_style="economist-tag",
        dark_mode=False,
    ),
    "bloomberg-dark": Theme(
        name="bloomberg-dark",
        display_name="Bloomberg Dark",
        description="High-contrast obsidian terminal dark theme with amber accents and tabular monospace.",
        background="#0B0E14",
        surface="#141A24",
        text_primary="#F1F5F9",
        text_secondary="#CBD5E1",
        text_muted="#7C8BA1",
        accent="#FF8C00",
        accent_text="#0B0E14",
        grid_color="#1F2937",
        axis_color="#64748B",
        watermark_color="#FF8C00",
        watermark_alpha=36,
        milestone_bg="#141B28",
        milestone_border="#FF8C00",
        milestone_text="#F8FAFC",
        milestone_subtext="#94A3B8",
        palette=(
            "#38BDF8",  # Sky cyan
            "#FF8C00",  # Terminal amber
            "#10B981",  # Emerald
            "#F43F5E",  # Coral rose
            "#A78BFA",  # Electric violet
            "#FACC15",  # Market gold
            "#22D3EE",  # Aqua
            "#FB923C",  # Signal orange
        ),
        title_font_role="sans",
        label_font_role="sans",
        value_font_role="mono",
        bar_radius=4,
        top_rule_style="bloomberg-header",
        dark_mode=True,
    ),
    "vox-bold": Theme(
        name="vox-bold",
        display_name="Vox Bold",
        description="High-energy YouTube explainer look with warm cream canvas and yellow highlight accents.",
        background="#FFFDF5",
        surface="#F4EFE0",
        text_primary="#18181B",
        text_secondary="#3F3F46",
        text_muted="#71717A",
        accent="#FACC15",
        accent_text="#18181B",
        grid_color="#E4DFCE",
        axis_color="#52525B",
        watermark_color="#18181B",
        watermark_alpha=24,
        milestone_bg="#18181B",
        milestone_border="#FACC15",
        milestone_text="#FFFDF5",
        milestone_subtext="#D4D4D8",
        palette=(
            "#2563EB",  # Bold cobalt
            "#DC2626",  # Punchy vermilion
            "#059669",  # Vivid emerald
            "#D97706",  # Deep marigold
            "#7C3AED",  # Electric purple
            "#0891B2",  # Explainer cyan
            "#DB2777",  # Bright magenta
            "#4F46E5",  # Indigo
        ),
        title_font_role="display",
        label_font_role="sans",
        value_font_role="mono",
        bar_radius=6,
        top_rule_style="vox-highlight",
        dark_mode=False,
    ),
}


def get_theme(name: str) -> Theme:
    key = name.strip().lower()
    if key not in THEMES:
        available = ", ".join(sorted(THEMES))
        raise KeyError(f"Unknown theme '{name}'. Available themes: {available}")
    return THEMES[key]


def list_themes() -> list[Theme]:
    return [THEMES[k] for k in ("ft-salmon", "economist-red", "bloomberg-dark", "vox-bold")]
