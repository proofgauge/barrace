"""2x supersampled broadcast/editorial frame renderer for barrace."""

from __future__ import annotations

from dataclasses import dataclass

from PIL import Image, ImageDraw

from .data import RaceDataset
from .fonts import load_font
from .physics import BarState, FrameState, SimulationConfig, simulate
from .themes import Theme, get_theme

RESOLUTION_PRESETS: dict[str, tuple[int, int]] = {
    "1080p": (1920, 1080),
    "720p": (1280, 720),
    "vertical": (1080, 1920),
    "9:16": (1080, 1920),
    "square": (1080, 1080),
    "1:1": (1080, 1080),
}


@dataclass(frozen=True)
class RenderConfig:
    """Visual configuration for rendering bar-chart race frames."""

    width: int = 1920
    height: int = 1080
    theme: str = "ft-salmon"
    top_n: int = 10
    supersample: int = 2
    transparent: bool = False
    show_milestones: bool = True
    show_total: bool = True
    show_legend: bool = True
    show_watermark: bool = True
    show_progress_bar: bool = True


def _hex_to_rgba(color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    c = color.lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), max(0, min(255, int(alpha))))


def _tint_color(color: str, factor: float) -> tuple[int, int, int]:
    r, g, b, _ = _hex_to_rgba(color)
    if factor >= 0:
        return (
            min(255, int(r + (255 - r) * factor)),
            min(255, int(g + (255 - g) * factor)),
            min(255, int(b + (255 - b) * factor)),
        )
    scale = max(0.0, 1.0 + factor)
    return (int(r * scale), int(g * scale), int(b * scale))


def _text_width(draw: ImageDraw.ImageDraw, text: str, font) -> float:
    if not text:
        return 0.0
    bbox = draw.textbbox((0, 0), text, font=font)
    return float(bbox[2] - bbox[0])


def _text_height(draw: ImageDraw.ImageDraw, text: str, font) -> float:
    if not text:
        return 0.0
    bbox = draw.textbbox((0, 0), text, font=font)
    return float(bbox[3] - bbox[1])


def _truncate_text(draw: ImageDraw.ImageDraw, text: str, font, max_width: float) -> str:
    if _text_width(draw, text, font) <= max_width:
        return text
    ellipsis = "…"
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if _text_width(draw, text[:mid].rstrip() + ellipsis, font) <= max_width:
            lo = mid
        else:
            hi = mid - 1
    return (text[:lo].rstrip() + ellipsis) if lo > 0 else ellipsis


def _assign_category_colors(dataset: RaceDataset, theme: Theme) -> dict[str, str]:
    cats: list[str] = []
    for name in dataset.names:
        c = dataset.categories.get(name, "Default")
        if c not in cats:
            cats.append(c)
    palette = theme.palette
    return {cat: palette[i % len(palette)] for i, cat in enumerate(cats)}


def _draw_rounded_right_bar(
    overlay: Image.Image,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    radius: int,
    color_hex: str,
    alpha: float,
    dark_mode: bool,
) -> None:
    """Draw a crisp bar with subtle top sheen and rounded right corners."""
    w = max(2, int(round(x1 - x0)))
    h = max(4, int(round(y1 - y0)))
    a = max(0, min(255, int(round(255 * alpha))))
    if a <= 1 or w <= 0 or h <= 0:
        return

    draw = ImageDraw.Draw(overlay, "RGBA")
    r = min(radius, h // 2, w // 2)
    base_rgba = _hex_to_rgba(color_hex, a)

    draw.rounded_rectangle([x0, y0, x0 + w, y0 + h], radius=r, fill=base_rgba)
    if r > 0 and w > r:
        draw.rectangle([x0, y0, x0 + r, y0 + h], fill=base_rgba)

    hl_rgb = _tint_color(color_hex, 0.24 if dark_mode else 0.18)
    hl_alpha = int(a * (0.45 if dark_mode else 0.35))
    hl_h = max(2, int(h * 0.14))
    draw.rectangle([x0, y0, max(x0 + 1, x0 + w - r // 2), y0 + hl_h], fill=(*hl_rgb, hl_alpha))

    edge_rgb = _tint_color(color_hex, 0.32 if dark_mode else -0.14)
    edge_w = max(2, min(4, w // 8))
    if w > edge_w * 2:
        draw.rounded_rectangle(
            [x0 + w - edge_w, y0 + 1, x0 + w, y0 + h - 1],
            radius=max(1, r // 2),
            fill=(*edge_rgb, int(a * 0.65)),
        )


def _row_positions(bars: list[BarState], slots: int) -> dict[int, float]:
    """Fit the moving rows in the plot without drawing one through another.

    Positions are in slots. A bar uses 0.66 slots. Keep both its labels and
    its rectangle together, with a small gutter when two springs cross.
    """
    # Rank before clipping to keep the incoming leader when both springs
    # pass the bottom edge together (notably for a one-row chart).
    visible = sorted(bars, key=lambda bar: (bar.rank, bar.entity_index))[:slots]
    visible.sort(key=lambda bar: (bar.rank_pos, bar.rank, bar.entity_index))

    # Subtract the required spacing and project onto nondecreasing positions
    # by pooling adjacent violations. This moves a group of colliding rows as
    # little as possible without nudging any well-separated neighbors.
    gap = 0.72
    groups: list[tuple[float, int]] = []
    for index, bar in enumerate(visible):
        total = bar.rank_pos - index * gap
        count = 1
        while groups and groups[-1][0] * count > total * groups[-1][1]:
            previous, size = groups.pop()
            total += previous
            count += size
        groups.append((total, count))

    limit = slots - 1 - (len(visible) - 1) * gap
    positions: dict[int, float] = {}
    for total, count in groups:
        start = max(0.0, min(limit, total / count))
        for _ in range(count):
            index = len(positions)
            bar = visible[index]
            fitted = start + index * gap
            # Preserve the original drawing coordinates on untouched rows.
            if abs(fitted - bar.rank_pos) < 1e-12:
                fitted = bar.rank_pos
            positions[bar.entity_index] = max(0.0, min(slots - 1.0, fitted))
    return positions


def render_frame(
    dataset: RaceDataset,
    frame: FrameState,
    config: RenderConfig | None = None,
) -> Image.Image:
    """Render a single FrameState into a studio-grade Pillow Image."""
    cfg = config or RenderConfig()
    theme = get_theme(cfg.theme)
    ss = max(1, min(3, int(cfg.supersample)))
    W = cfg.width * ss
    H = cfg.height * ss
    is_vertical = cfg.height > cfg.width

    scale = (min(W, H) / 1080.0) * (0.88 if is_vertical else 1.0)

    if cfg.transparent:
        canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    else:
        canvas = Image.new("RGBA", (W, H), _hex_to_rgba(theme.background, 255))

    chrome_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(chrome_ov, "RGBA")

    pad_x = int(round(W * (0.052 if not is_vertical else 0.06)))
    pad_top = int(round(H * (0.040 if not is_vertical else 0.038)))
    pad_bottom = int(round(H * (0.040 if not is_vertical else 0.035)))

    # 1. Theme-specific top editorial chrome
    header_y = pad_top
    if theme.top_rule_style == "ft-bar":
        rule_h = max(3, int(round(6 * scale)))
        draw.rectangle([0, 0, W, rule_h], fill=_hex_to_rgba(theme.accent, 255))
        bar_w = int(round(72 * scale))
        bar_h = max(4, int(round(6 * scale)))
        draw.rectangle([pad_x, header_y, pad_x + bar_w, header_y + bar_h], fill=_hex_to_rgba(theme.accent, 255))
        header_y += bar_h + int(round(12 * scale))
    elif theme.top_rule_style == "economist-tag":
        rule_h = max(2, int(round(3 * scale)))
        draw.rectangle([pad_x, pad_top, W - pad_x, pad_top + rule_h], fill=_hex_to_rgba(theme.accent, 255))
        tag_w = int(round(60 * scale))
        tag_h = int(round(18 * scale))
        draw.rectangle([pad_x, pad_top, pad_x + tag_w, pad_top + tag_h], fill=_hex_to_rgba(theme.accent, 255))
        header_y = pad_top + tag_h + int(round(14 * scale))
    elif theme.top_rule_style == "bloomberg-header":
        strip_h = int(round(40 * scale))
        draw.rectangle([0, 0, W, strip_h], fill=_hex_to_rgba(theme.surface, 235 if cfg.transparent else 255))
        draw.line([(0, strip_h), (W, strip_h)], fill=_hex_to_rgba(theme.accent, 190), width=max(1, int(round(2 * scale))))
        dot_r = max(3, int(round(5 * scale)))
        dot_cx = pad_x + dot_r
        dot_cy = strip_h // 2
        draw.ellipse([dot_cx - dot_r, dot_cy - dot_r, dot_cx + dot_r, dot_cy + dot_r], fill=_hex_to_rgba(theme.accent, 255))
        badge_font = load_font("mono", int(round(17 * scale)), "bold")
        draw.text(
            (dot_cx + dot_r + int(round(12 * scale)), dot_cy),
            "BARRACE // LIVE TELEMETRY",
            font=badge_font,
            fill=_hex_to_rgba(theme.accent, 255),
            anchor="lm",
        )
        period_top_font = load_font("mono", int(round(17 * scale)), "semibold")
        draw.text(
            (W - pad_x, dot_cy),
            f"PERIOD {frame.period_label}",
            font=period_top_font,
            fill=_hex_to_rgba(theme.text_secondary, 255),
            anchor="rm",
        )
        header_y = strip_h + int(round(20 * scale))
    elif theme.top_rule_style == "vox-highlight":
        rule_h = max(4, int(round(8 * scale)))
        draw.rectangle([0, 0, W, rule_h], fill=_hex_to_rgba(theme.text_primary, 255))
        kicker_font = load_font("sans", int(round(17 * scale)), "bold")
        kicker = "EXPLAINER DATA"
        kw = _text_width(draw, kicker, kicker_font)
        kh = int(round(28 * scale))
        draw.rectangle(
            [pad_x, header_y, pad_x + kw + int(round(20 * scale)), header_y + kh],
            fill=_hex_to_rgba(theme.accent, 255),
        )
        draw.text(
            (pad_x + int(round(10 * scale)), header_y + kh // 2),
            kicker,
            font=kicker_font,
            fill=_hex_to_rgba(theme.accent_text, 255),
            anchor="lm",
        )
        header_y += kh + int(round(10 * scale))

    # 2. Title & Subtitle
    title_size = int(round((46 if not is_vertical else 44) * scale))
    title_font = load_font(theme.title_font_role, title_size, "bold", dataset.title)
    max_title_w = W - 2 * pad_x
    while title_size > int(22 * scale) and _text_width(draw, dataset.title, title_font) > max_title_w:
        title_size = int(title_size * 0.92)
        title_font = load_font(theme.title_font_role, title_size, "bold", dataset.title)

    draw.text(
        (pad_x, header_y),
        dataset.title,
        font=title_font,
        fill=_hex_to_rgba(theme.text_primary, 255),
        anchor="lt",
    )
    title_h = int(round(_text_height(draw, dataset.title, title_font)))
    cur_y = header_y + title_h + int(round(10 * scale))

    if dataset.subtitle:
        sub_size = int(round(23 * scale))
        sub_font = load_font("sans", sub_size, "regular", dataset.subtitle)
        sub_text = _truncate_text(draw, dataset.subtitle, sub_font, max_title_w)
        draw.text(
            (pad_x, cur_y),
            sub_text,
            font=sub_font,
            fill=_hex_to_rgba(theme.text_secondary, 255),
            anchor="lt",
        )
        cur_y += int(round(_text_height(draw, sub_text, sub_font))) + int(round(14 * scale))

    # 3. Category Legend
    cat_colors = _assign_category_colors(dataset, theme)
    distinct_cats = list(cat_colors.keys())
    if cfg.show_legend and len(distinct_cats) > 1 and not (len(distinct_cats) == 1 and distinct_cats[0] == "Default"):
        leg_font = load_font("sans", int(round(19 * scale)), "semibold")
        swatch_r = int(round(7 * scale))
        lx = pad_x
        ly = cur_y + int(round(8 * scale))
        row_h = int(round(28 * scale))
        for cat in distinct_cats:
            tw = _text_width(draw, cat, leg_font)
            item_w = swatch_r * 2 + int(round(9 * scale)) + tw + int(round(24 * scale))
            if lx + item_w > W - pad_x and lx > pad_x:
                lx = pad_x
                ly += row_h
            draw.ellipse(
                [lx, ly - swatch_r, lx + swatch_r * 2, ly + swatch_r],
                fill=_hex_to_rgba(cat_colors[cat], 255),
            )
            draw.text(
                (lx + swatch_r * 2 + int(round(9 * scale)), ly),
                cat,
                font=leg_font,
                fill=_hex_to_rgba(theme.text_secondary, 255),
                anchor="lm",
            )
            lx += int(round(item_w))
        cur_y = ly + int(round(24 * scale))
    else:
        cur_y += int(round(8 * scale))

    # 4. Plot Area Geometry
    footer_h = int(round(46 * scale))
    axis_header_h = int(round(34 * scale))
    plot_top = cur_y + axis_header_h
    plot_bottom = H - pad_bottom - footer_h
    plot_height = max(100, plot_bottom - plot_top)

    label_gutter = int(round(W * (0.205 if not is_vertical else 0.295)))
    value_gutter = int(round(W * (0.105 if not is_vertical else 0.145)))
    plot_left = pad_x + label_gutter
    plot_right = W - pad_x - value_gutter
    plot_width = max(120, plot_right - plot_left)

    # 5. Dynamic Vertical Gridlines + Top Axis Tick Labels (alpha-composited cleanly)
    tick_font = load_font(theme.value_font_role, int(round(18 * scale)), "regular")
    grid_line_w = max(1, int(round(1.4 * scale)))
    for tick in frame.grid_ticks:
        frac = tick.value / max(frame.axis_max, 1e-9)
        if frac < 0.0 or frac > 1.02:
            continue
        gx = plot_left + frac * plot_width
        g_alpha = int(round(255 * tick.alpha * (0.85 if theme.dark_mode else 0.78)))
        draw.line(
            [(gx, plot_top - int(round(6 * scale))), (gx, plot_bottom)],
            fill=_hex_to_rgba(theme.grid_color, g_alpha),
            width=grid_line_w,
        )
        t_alpha = int(round(255 * tick.alpha))
        draw.text(
            (gx, plot_top - int(round(12 * scale))),
            tick.label,
            font=tick_font,
            fill=_hex_to_rgba(theme.text_muted, t_alpha),
            anchor="mb",
        )

    draw.line(
        [(plot_left, plot_top - int(round(4 * scale))), (plot_left, plot_bottom)],
        fill=_hex_to_rgba(theme.axis_color, 215),
        width=max(2, int(round(2 * scale))),
    )

    # 6. Large Subtle Period Watermark & Rolling Total (alpha-composited cleanly behind bars)
    watermark_bottom_y = plot_bottom - int(round(8 * scale))
    total_block_h = 0
    if cfg.show_total:
        tot_label_font = load_font("sans", int(round(17 * scale)), "semibold")
        tot_val_font = load_font(theme.value_font_role, int(round(32 * scale)), "bold")
        tot_str = dataset.format_value(frame.rolling_total)
        tot_lbl = dataset.total_label.upper()

        val_y = watermark_bottom_y
        draw.text(
            (W - pad_x, val_y),
            tot_str,
            font=tot_val_font,
            fill=_hex_to_rgba(theme.text_secondary, 225),
            anchor="rb",
        )
        val_h = int(round(_text_height(draw, tot_str, tot_val_font)))
        lbl_y = val_y - val_h - int(round(5 * scale))
        draw.text(
            (W - pad_x, lbl_y),
            tot_lbl,
            font=tot_label_font,
            fill=_hex_to_rgba(theme.text_muted, 210),
            anchor="rb",
        )
        total_block_h = val_h + int(round(_text_height(draw, tot_lbl, tot_label_font))) + int(round(16 * scale))

    watermark_top_y = watermark_bottom_y - total_block_h
    if cfg.show_watermark:
        wm_size = int(round((138 if not is_vertical else 102) * scale))
        wm_font = load_font(theme.value_font_role, wm_size, "bold")
        wm_y = watermark_bottom_y - total_block_h
        # Draw watermark at true subtle translucent alpha (48-64 out of 255)
        wm_alpha = max(44, min(72, theme.watermark_alpha + 26))
        draw.text(
            (W - pad_x, wm_y),
            frame.period_label,
            font=wm_font,
            fill=_hex_to_rgba(theme.watermark_color, wm_alpha),
            anchor="rb",
        )
        wm_h = int(round(_text_height(draw, frame.period_label, wm_font)))
        watermark_top_y = wm_y - wm_h - int(round(18 * scale))

    # Composite chrome + grid + subtle watermark onto canvas
    canvas = Image.alpha_composite(canvas, chrome_ov)

    # 7. Render Bars with Spring-Damped Vertical Positions (strictly clipped to plot zone)
    n_slots = max(1, min(cfg.top_n, dataset.n_entities))
    slot_pitch = plot_height / float(n_slots)
    bar_h = max(10.0, slot_pitch * 0.66)

    name_font_size = max(11, min(int(round(25 * scale)), int(round(bar_h * 0.56))))
    val_font_size = max(11, min(int(round(23 * scale)), int(round(bar_h * 0.52))))
    rank_font_size = max(10, min(int(round(18 * scale)), int(round(bar_h * 0.44))))

    rank_font = load_font("mono", rank_font_size, "bold")
    val_font = load_font(theme.value_font_role, val_font_size, "bold")

    rank_badge_w = int(round(36 * scale))
    name_max_w = max(40.0, label_gutter - rank_badge_w - int(round(22 * scale)))

    bar_overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ov_draw = ImageDraw.Draw(bar_overlay, "RGBA")

    positions = _row_positions(frame.bars, n_slots)
    for bar in frame.bars:
        if bar.entity_index not in positions:
            continue
        y_center = plot_top + (positions[bar.entity_index] + 0.5) * slot_pitch
        y0 = y_center - bar_h / 2.0
        y1 = y_center + bar_h / 2.0

        bar_frac = max(0.0, min(1.0, bar.value / max(frame.axis_max, 1e-9)))
        x1 = plot_left + max(4.0, bar_frac * plot_width)
        color_hex = cat_colors.get(bar.category, theme.palette[bar.entity_index % len(theme.palette)])

        _draw_rounded_right_bar(
            bar_overlay,
            plot_left,
            y0,
            x1,
            y1,
            radius=int(round(theme.bar_radius * scale)),
            color_hex=color_hex,
            alpha=bar.alpha,
            dark_mode=theme.dark_mode,
        )

        a_int = max(0, min(255, int(round(255 * bar.alpha))))

        rank_num = str(bar.rank + 1)
        is_leader = bar.rank == 0
        pill_x = pad_x + rank_badge_w // 2
        if is_leader:
            pill_r = max(10, int(round(14 * scale)))
            ov_draw.rounded_rectangle(
                [pill_x - pill_r, y_center - pill_r, pill_x + pill_r, y_center + pill_r],
                radius=max(3, int(round(5 * scale))),
                fill=_hex_to_rgba(theme.accent, a_int),
            )
            ov_draw.text(
                (pill_x, y_center),
                rank_num,
                font=rank_font,
                fill=_hex_to_rgba(theme.accent_text, a_int),
                anchor="mm",
            )
        else:
            ov_draw.text(
                (pill_x, y_center),
                rank_num,
                font=rank_font,
                fill=_hex_to_rgba(theme.text_muted, int(a_int * 0.85)),
                anchor="mm",
            )

        name_font = load_font(theme.label_font_role, name_font_size, "bold" if is_leader else "semibold", bar.name)
        display_name = _truncate_text(ov_draw, bar.name, name_font, name_max_w)
        ov_draw.text(
            (plot_left - int(round(14 * scale)), y_center),
            display_name,
            font=name_font,
            fill=_hex_to_rgba(theme.text_primary, a_int),
            anchor="rm",
        )

        val_str = dataset.format_value(bar.value)
        val_x = min(x1 + int(round(12 * scale)), W - pad_x - _text_width(ov_draw, val_str, val_font))
        ov_draw.text(
            (val_x, y_center),
            val_str,
            font=val_font,
            fill=_hex_to_rgba(theme.text_primary if is_leader else theme.text_secondary, a_int),
            anchor="lm",
        )

    # Hard-clip bar_overlay so exiting bars never bleed into the header or footer
    clip_mask = Image.new("L", (W, H), 0)
    clip_draw = ImageDraw.Draw(clip_mask)
    clip_draw.rectangle([0, max(0, plot_top - int(round(4 * scale))), W, min(H, plot_bottom + int(round(4 * scale)))], fill=255)
    r_ch, g_ch, b_ch, a_ch = bar_overlay.split()
    clipped_a = Image.composite(a_ch, Image.new("L", (W, H), 0), clip_mask)
    bar_overlay = Image.merge("RGBA", (r_ch, g_ch, b_ch, clipped_a))

    canvas = Image.alpha_composite(canvas, bar_overlay)

    # 8. Optional Milestone Event Callout Banner (lower-right above watermark)
    if cfg.show_milestones and frame.active_milestone is not None and frame.active_milestone.alpha > 0.02:
        ms = frame.active_milestone
        m_alpha = ms.alpha
        slide_px = int(round(ms.slide * 24 * scale))

        ms_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        md = ImageDraw.Draw(ms_ov, "RGBA")

        ms_title_font = load_font("sans", int(round(24 * scale)), "bold", ms.milestone.label)
        ms_detail_font = load_font("sans", int(round(18 * scale)), "regular", ms.milestone.detail)
        ms_pill_font = load_font("mono", int(round(15 * scale)), "bold")

        pill_txt = ms.milestone.period_label or dataset.format_period(ms.milestone.period)
        card_max_w = int(round(W * (0.37 if not is_vertical else 0.62)))
        inner_pad_x = int(round(20 * scale))
        inner_pad_y = int(round(16 * scale))
        stripe_w = max(5, int(round(6 * scale)))

        title_txt = _truncate_text(md, ms.milestone.label, ms_title_font, card_max_w - inner_pad_x * 2 - stripe_w)
        detail_txt = (
            _truncate_text(md, ms.milestone.detail, ms_detail_font, card_max_w - inner_pad_x * 2 - stripe_w)
            if ms.milestone.detail
            else ""
        )

        pill_w = _text_width(md, pill_txt, ms_pill_font) + int(round(18 * scale))
        pill_h = int(round(25 * scale))
        content_w = max(
            pill_w,
            _text_width(md, title_txt, ms_title_font),
            _text_width(md, detail_txt, ms_detail_font) if detail_txt else 0.0,
        )
        card_w = min(card_max_w, int(round(content_w)) + inner_pad_x * 2 + stripe_w)

        title_h_px = int(round(_text_height(md, title_txt, ms_title_font)))
        detail_h_px = int(round(_text_height(md, detail_txt, ms_detail_font))) if detail_txt else 0
        card_h = (
            inner_pad_y * 2
            + pill_h
            + int(round(10 * scale))
            + title_h_px
            + (int(round(8 * scale)) + detail_h_px if detail_txt else 0)
        )

        card_x1 = W - pad_x
        card_x0 = card_x1 - card_w
        card_y1 = watermark_top_y + slide_px
        card_y0 = card_y1 - card_h

        bg_a = int(round(244 * m_alpha))
        fg_a = int(round(255 * m_alpha))

        sh_off = max(2, int(round(5 * scale)))
        md.rounded_rectangle(
            [card_x0 + sh_off, card_y0 + sh_off, card_x1 + sh_off, card_y1 + sh_off],
            radius=int(round(9 * scale)),
            fill=(0, 0, 0, int(round(38 * m_alpha))),
        )
        md.rounded_rectangle(
            [card_x0, card_y0, card_x1, card_y1],
            radius=int(round(9 * scale)),
            fill=_hex_to_rgba(theme.milestone_bg, bg_a),
            outline=_hex_to_rgba(theme.grid_color, int(round(190 * m_alpha))),
            width=max(1, int(round(1.6 * scale))),
        )
        md.rounded_rectangle(
            [card_x0, card_y0, card_x0 + stripe_w + int(round(2 * scale)), card_y1],
            radius=int(round(4 * scale)),
            fill=_hex_to_rgba(theme.milestone_border, fg_a),
        )

        tx = card_x0 + stripe_w + inner_pad_x
        ty = card_y0 + inner_pad_y
        md.rounded_rectangle(
            [tx, ty, tx + pill_w, ty + pill_h],
            radius=int(round(4 * scale)),
            fill=_hex_to_rgba(theme.accent, fg_a),
        )
        md.text(
            (tx + pill_w / 2.0, ty + pill_h / 2.0),
            pill_txt,
            font=ms_pill_font,
            fill=_hex_to_rgba(theme.accent_text, fg_a),
            anchor="mm",
        )
        ty += pill_h + int(round(10 * scale))
        md.text(
            (tx, ty),
            title_txt,
            font=ms_title_font,
            fill=_hex_to_rgba(theme.milestone_text, fg_a),
            anchor="lt",
        )
        if detail_txt:
            ty += title_h_px + int(round(8 * scale))
            md.text(
                (tx, ty),
                detail_txt,
                font=ms_detail_font,
                fill=_hex_to_rgba(theme.milestone_subtext, fg_a),
                anchor="lt",
            )
        canvas = Image.alpha_composite(canvas, ms_ov)

    # 9. Footer: Source Citation & Timeline Progress Bar
    footer_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    fd = ImageDraw.Draw(footer_ov, "RGBA")
    footer_y = H - pad_bottom - int(round(12 * scale))
    if dataset.source:
        src_font = load_font("sans", int(round(17 * scale)), "regular", dataset.source)
        fd.text(
            (pad_x, footer_y),
            dataset.source,
            font=src_font,
            fill=_hex_to_rgba(theme.text_muted, 235),
            anchor="lm",
        )

    if cfg.show_progress_bar:
        pb_w = int(round(W * 0.22))
        pb_h = max(4, int(round(6 * scale)))
        pb_x1 = W - pad_x
        pb_x0 = pb_x1 - pb_w
        pb_y0 = footer_y - pb_h // 2
        pb_y1 = pb_y0 + pb_h
        fd.rounded_rectangle(
            [pb_x0, pb_y0, pb_x1, pb_y1],
            radius=pb_h // 2,
            fill=_hex_to_rgba(theme.grid_color, 190),
        )
        fill_w = max(pb_h, int(round(pb_w * max(0.0, min(1.0, frame.progress)))))
        fd.rounded_rectangle(
            [pb_x0, pb_y0, pb_x0 + fill_w, pb_y1],
            radius=pb_h // 2,
            fill=_hex_to_rgba(theme.accent, 255),
        )

    canvas = Image.alpha_composite(canvas, footer_ov)

    if ss > 1:
        canvas = canvas.resize((cfg.width, cfg.height), Image.Resampling.LANCZOS)

    return canvas if cfg.transparent else canvas.convert("RGB")


def render_proof_sheet(
    output_width: int = 2400,
    output_height: int = 1480,
) -> Image.Image:
    """Render a high-resolution 2x2 showcase of all 4 themes with active milestone callouts."""
    from .samples import sample_historical_empires, sample_tech_market_cap, sample_world_gdp

    panels: list[tuple[str, str, RaceDataset, float]] = [
        ("ft-salmon", "FT SALMON • World Nominal GDP", sample_world_gdp(), 2012.0),
        ("economist-red", "ECONOMIST RED • Historical Empires Population", sample_historical_empires(), 1864.0),
        ("bloomberg-dark", "BLOOMBERG DARK • Global Tech Market Cap", sample_tech_market_cap(), 2025.0),
        ("vox-bold", "VOX BOLD • World Nominal GDP", sample_world_gdp(), 2024.2),
    ]

    bg = Image.new("RGB", (output_width, output_height), (15, 18, 25))
    draw = ImageDraw.Draw(bg)

    margin = 48
    gap = 34
    header_h = 110
    card_label_h = 34

    title_font = load_font("sans", 42, "bold")
    sub_font = load_font("sans", 20, "regular")
    tag_font = load_font("mono", 17, "bold")

    draw.text((margin, 32), "barrace v1.0.0 — Broadcast Theme & Milestone Showcase", font=title_font, fill=(241, 245, 249))
    draw.text(
        (margin, 82),
        "Cubic-spline interpolation • Spring-damped rank swaps • Dynamic auto-scaling gridlines • Editorial themes",
        font=sub_font,
        fill=(148, 163, 184),
    )

    cell_w = (output_width - margin * 2 - gap) // 2
    cell_h = (output_height - header_h - margin - gap) // 2
    frame_h = cell_h - card_label_h

    for idx, (theme_name, caption_prefix, ds, target_period) in enumerate(panels):
        col = idx % 2
        row = idx // 2
        x0 = margin + col * (cell_w + gap)
        y0 = header_h + row * (cell_h + gap)

        sim_cfg = SimulationConfig(fps=15, duration=8.0, hold_end=0.5, top_n=8)
        frames = simulate(ds, sim_cfg)
        frame = frames[-1] if target_period >= ds.periods[-1] else min(frames, key=lambda f: abs(f.period - target_period))

        rcfg = RenderConfig(
            width=cell_w,
            height=frame_h,
            theme=theme_name,
            top_n=8,
            supersample=2,
        )
        img = render_frame(ds, frame, rcfg)

        caption = f"{caption_prefix} ({frame.period_label})"
        draw.text((x0 + 4, y0 + 7), caption, font=tag_font, fill=(203, 213, 225))
        draw.rectangle(
            [x0 - 1, y0 + card_label_h - 1, x0 + cell_w + 1, y0 + card_label_h + frame_h + 1],
            outline=(51, 65, 85),
            width=2,
        )
        bg.paste(img, (x0, y0 + card_label_h))

    return bg
