"""Command-line interface for barrace."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .data import load_dataset, to_json, to_long_csv
from .export import export_auto
from .physics import SimulationConfig
from .renderer import RESOLUTION_PRESETS, RenderConfig, render_proof_sheet
from .samples import get_sample, list_samples
from .studio import run_studio
from .themes import list_themes


def _parse_resolution(spec: str) -> tuple[int, int]:
    key = spec.strip().lower()
    if key in RESOLUTION_PRESETS:
        return RESOLUTION_PRESETS[key]
    if "x" in key:
        parts = key.split("x", 1)
        return int(parts[0]), int(parts[1])
    raise ValueError(f"Invalid resolution '{spec}'. Use 1080p, 720p, 9:16, 1:1, or WxH.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="barrace",
        description="Broadcast-grade animated bar-chart race renderer for YouTube data, economics, and history channels.",
    )
    parser.add_argument("--version", action="version", version=f"barrace {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    # render
    p_render = sub.add_parser("render", help="Render a bar-chart race to PNG, GIF, MP4, or WebM.")
    src_group = p_render.add_mutually_exclusive_group(required=True)
    src_group.add_argument("-i", "--input", help="Path to CSV (wide or long) or JSON dataset.")
    src_group.add_argument("--sample", help="Use a built-in sample dataset (e.g. world-gdp, historical-empires, tech-market-cap).")
    p_render.add_argument("-o", "--output", required=True, help="Output file path (.png, .gif, .mp4, .webm).")
    p_render.add_argument("--theme", default="ft-salmon", help="Theme name (ft-salmon, economist-red, bloomberg-dark, vox-bold).")
    p_render.add_argument("--resolution", default="1080p", help="Resolution preset (1080p, 720p, 9:16, 1:1) or WxH.")
    p_render.add_argument("--top-n", type=int, default=10, help="Number of visible top bars (default: 10).")
    p_render.add_argument("--fps", type=int, default=30, help="Frames per second (default: 30).")
    p_render.add_argument("--duration", type=float, default=12.0, help="Animation duration in seconds (default: 12.0).")
    p_render.add_argument("--hold-end", type=float, default=1.5, help="Hold seconds on final frame (default: 1.5).")
    p_render.add_argument("--progress", type=float, default=1.0, help="Progress (0.0..1.0) for single-frame PNG export.")
    p_render.add_argument("--interpolation", choices=["cubic", "linear"], default="cubic", help="Value interpolation mode.")
    p_render.add_argument("--supersample", type=int, default=2, help="Supersampling factor (1 or 2, default: 2).")
    p_render.add_argument("--transparent", action="store_true", help="Transparent background (PNG / VP9 WebM alpha).")
    p_render.add_argument("--no-milestones", action="store_true", help="Hide milestone callout banners.")
    p_render.add_argument("--no-total", action="store_true", help="Hide animated rolling total counter.")
    p_render.add_argument("--title", help="Override chart title.")
    p_render.add_argument("--subtitle", help="Override chart subtitle.")
    p_render.add_argument("--source", help="Override source citation.")

    # samples
    p_samples = sub.add_parser("samples", help="List or export built-in sample datasets.")
    p_samples.add_argument("--dump", help="Dump a named sample dataset to stdout.")
    p_samples.add_argument("--format", choices=["json", "csv"], default="json", help="Format for --dump.")

    # themes
    sub.add_parser("themes", help="List available editorial and broadcast themes.")

    # studio
    p_studio = sub.add_parser("studio", help="Launch the local dark-mode barrace studio Web UI.")
    p_studio.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1).")
    p_studio.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765).")

    # proof-sheet
    p_proof = sub.add_parser("proof-sheet", help="Render a 2x2 showcase of all 4 themes and milestones.")
    p_proof.add_argument("-o", "--output", default="docs/proof-sheet.png", help="Output PNG path.")
    p_proof.add_argument("--width", type=int, default=2400, help="Sheet width in pixels.")
    p_proof.add_argument("--height", type=int, default=1480, help="Sheet height in pixels.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return _run(args)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


def _run(args: argparse.Namespace) -> int:

    if args.command == "themes":
        for t in list_themes():
            print(f"{t.name:<16} {t.display_name:<16} {t.description}")
        return 0

    if args.command == "samples":
        if args.dump:
            ds = get_sample(args.dump)
            print(to_long_csv(ds) if args.format == "csv" else to_json(ds))
            return 0
        for key, desc in list_samples():
            print(f"{key:<20} {desc}")
        return 0

    if args.command == "studio":
        run_studio(host=args.host, port=args.port)
        return 0

    if args.command == "proof-sheet":
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        img = render_proof_sheet(output_width=args.width, output_height=args.height)
        img.save(out, format="PNG", optimize=True)
        print(f"Wrote proof sheet: {out}")
        return 0

    if args.command == "render":
        if args.sample:
            ds = get_sample(args.sample)
            if args.title:
                ds.title = args.title
            if args.subtitle:
                ds.subtitle = args.subtitle
            if args.source:
                ds.source = args.source
        else:
            ds = load_dataset(args.input, title=args.title, subtitle=args.subtitle, source=args.source)

        width, height = _parse_resolution(args.resolution)
        sim_cfg = SimulationConfig(
            fps=args.fps,
            duration=args.duration,
            hold_end=args.hold_end,
            top_n=args.top_n,
            interpolation=args.interpolation,
        )
        render_cfg = RenderConfig(
            width=width,
            height=height,
            theme=args.theme,
            top_n=args.top_n,
            supersample=args.supersample,
            transparent=args.transparent,
            show_milestones=not args.no_milestones,
            show_total=not args.no_total,
        )
        out = export_auto(ds, args.output, sim_config=sim_cfg, render_config=render_cfg, progress=args.progress)
        print(f"Rendered: {out}")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
