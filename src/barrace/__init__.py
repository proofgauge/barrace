"""barrace — Broadcast-grade animated bar-chart race renderer."""

from .data import Milestone, RaceDataset, load_dataset, parse_csv, parse_json, to_json, to_long_csv
from .export import export_auto, export_gif, export_mp4, export_png, export_webm
from .physics import (
    ActiveMilestone,
    BarState,
    FrameState,
    GridTick,
    SimulationConfig,
    interpolate_values,
    simulate,
)
from .renderer import RESOLUTION_PRESETS, RenderConfig, render_frame, render_proof_sheet
from .samples import SAMPLES, get_sample, list_samples
from .themes import THEMES, Theme, get_theme, list_themes

__version__ = "1.0.0"

__all__ = [
    "__version__",
    "ActiveMilestone",
    "BarState",
    "FrameState",
    "GridTick",
    "Milestone",
    "RaceDataset",
    "RenderConfig",
    "RESOLUTION_PRESETS",
    "SAMPLES",
    "SimulationConfig",
    "THEMES",
    "Theme",
    "export_auto",
    "export_gif",
    "export_mp4",
    "export_png",
    "export_webm",
    "get_sample",
    "get_theme",
    "interpolate_values",
    "list_samples",
    "list_themes",
    "load_dataset",
    "parse_csv",
    "parse_json",
    "render_frame",
    "render_proof_sheet",
    "simulate",
    "to_json",
    "to_long_csv",
]
