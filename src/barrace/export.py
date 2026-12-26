"""Export pipeline for PNG, animated GIF, MP4, and transparent-alpha WebM via FFmpeg."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from barrace._output import gif_delays, staged_output

from .data import RaceDataset
from .physics import FrameState, SimulationConfig, simulate
from .renderer import RenderConfig, render_frame


def _require_ffmpeg() -> str:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required for video export but was not found on PATH.")
    return ffmpeg


def export_png(
    dataset: RaceDataset,
    output_path: str | Path,
    *,
    sim_config: SimulationConfig | None = None,
    render_config: RenderConfig | None = None,
    progress: float = 1.0,
) -> Path:
    """Render a single frame at the given progress (0.0..1.0) to PNG."""
    final = Path(output_path)
    with staged_output(final) as out:
        frames = simulate(dataset, sim_config)
        idx = min(len(frames) - 1, max(0, int(round(progress * (len(frames) - 1)))))
        img = render_frame(dataset, frames[idx], render_config)
        img.save(out, format="PNG", optimize=True)
        return final


def _render_frames_to_dir(
    dataset: RaceDataset,
    frames: list[FrameState],
    render_config: RenderConfig,
    tmp_dir: Path,
) -> None:
    for i, frame in enumerate(frames):
        img = render_frame(dataset, frame, render_config)
        img.save(tmp_dir / f"frame_{i:05d}.png", format="PNG")


def export_gif(
    dataset: RaceDataset,
    output_path: str | Path,
    *,
    sim_config: SimulationConfig | None = None,
    render_config: RenderConfig | None = None,
) -> Path:
    """Export an animated GIF using FFmpeg 2-pass palettegen/paletteuse (or Pillow fallback)."""
    final = Path(output_path)
    with staged_output(final) as out:
        scfg = sim_config or SimulationConfig(fps=15, duration=8.0, hold_end=1.2)
        rcfg = render_config or RenderConfig(width=960, height=540)
        frames = simulate(dataset, scfg)

        ffmpeg = shutil.which("ffmpeg")
        if ffmpeg:
            with tempfile.TemporaryDirectory(prefix="barrace_gif_") as tmp:
                tmp_dir = Path(tmp)
                _render_frames_to_dir(dataset, frames, rcfg, tmp_dir)
                palette_path = tmp_dir / "palette.png"
                pattern = str(tmp_dir / "frame_%05d.png")
                subprocess.run(
                    [
                        ffmpeg,
                        "-y",
                        "-framerate",
                        str(scfg.fps),
                        "-i",
                        pattern,
                        "-vf",
                        "palettegen=max_colors=256:stats_mode=diff",
                        str(palette_path),
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                subprocess.run(
                    [
                        ffmpeg,
                        "-y",
                        "-framerate",
                        str(scfg.fps),
                        "-i",
                        pattern,
                        "-i",
                        str(palette_path),
                        "-lavfi",
                        "paletteuse=dither=sierra2_4a",
                        "-loop",
                        "0",
                        str(out),
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            return final

        # Pure-Pillow fallback if FFmpeg is unavailable
        imgs = [render_frame(dataset, f, rcfg).convert("P", palette=1, colors=256) for f in frames]
        duration_ms = gif_delays(len(imgs), scfg.fps)
        imgs[0].save(out, save_all=True, append_images=imgs[1:], duration=duration_ms, loop=0, optimize=True)
        return final


def export_mp4(
    dataset: RaceDataset,
    output_path: str | Path,
    *,
    sim_config: SimulationConfig | None = None,
    render_config: RenderConfig | None = None,
    crf: int = 18,
) -> Path:
    """Export an H.264 MP4 video via FFmpeg piped raw RGB frames."""
    ffmpeg = _require_ffmpeg()
    final = Path(output_path)
    with staged_output(final) as out:
        scfg = sim_config or SimulationConfig(fps=30, duration=12.0, hold_end=1.5)
        rcfg = render_config or RenderConfig(width=1920, height=1080, transparent=False)
        # Ensure even dimensions for yuv420p
        w = rcfg.width - (rcfg.width % 2)
        h = rcfg.height - (rcfg.height % 2)
        if w != rcfg.width or h != rcfg.height:
            rcfg = RenderConfig(
                width=w,
                height=h,
                theme=rcfg.theme,
                top_n=rcfg.top_n,
                supersample=rcfg.supersample,
                transparent=False,
                show_milestones=rcfg.show_milestones,
                show_total=rcfg.show_total,
                show_legend=rcfg.show_legend,
                show_watermark=rcfg.show_watermark,
                show_progress_bar=rcfg.show_progress_bar,
            )

        frames = simulate(dataset, scfg)
        cmd = [
            ffmpeg,
            "-y",
            "-f",
            "rawvideo",
            "-vcodec",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{rcfg.width}x{rcfg.height}",
            "-r",
            str(scfg.fps),
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            str(crf),
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(out),
        ]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        assert proc.stdin is not None
        try:
            for frame in frames:
                img = render_frame(dataset, frame, rcfg).convert("RGB")
                proc.stdin.write(img.tobytes())
            proc.stdin.close()
            stderr = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
            ret = proc.wait()
            if ret != 0:
                raise RuntimeError(f"FFmpeg MP4 export failed (exit {ret}): {stderr[-500:]}")
        finally:
            if proc.stdin and not proc.stdin.closed:
                proc.stdin.close()
        return final


def export_webm(
    dataset: RaceDataset,
    output_path: str | Path,
    *,
    sim_config: SimulationConfig | None = None,
    render_config: RenderConfig | None = None,
    crf: int = 24,
) -> Path:
    """Export a transparent-alpha VP9 WebM video via FFmpeg."""
    ffmpeg = _require_ffmpeg()
    final = Path(output_path)
    with staged_output(final) as out:
        scfg = sim_config or SimulationConfig(fps=30, duration=12.0, hold_end=1.5)
        base_rcfg = render_config or RenderConfig(width=1920, height=1080, transparent=True)
        w = base_rcfg.width - (base_rcfg.width % 2)
        h = base_rcfg.height - (base_rcfg.height % 2)
        rcfg = RenderConfig(
            width=w,
            height=h,
            theme=base_rcfg.theme,
            top_n=base_rcfg.top_n,
            supersample=base_rcfg.supersample,
            transparent=base_rcfg.transparent,
            show_milestones=base_rcfg.show_milestones,
            show_total=base_rcfg.show_total,
            show_legend=base_rcfg.show_legend,
            show_watermark=base_rcfg.show_watermark,
            show_progress_bar=base_rcfg.show_progress_bar,
        )

        frames = simulate(dataset, scfg)
        pix_in = "rgba" if rcfg.transparent else "rgb24"
        pix_out = "yuva420p" if rcfg.transparent else "yuv420p"
        cmd = [
            ffmpeg,
            "-y",
            "-f",
            "rawvideo",
            "-vcodec",
            "rawvideo",
            "-pix_fmt",
            pix_in,
            "-s",
            f"{rcfg.width}x{rcfg.height}",
            "-r",
            str(scfg.fps),
            "-i",
            "-",
            "-c:v",
            "libvpx-vp9",
            "-crf",
            str(crf),
            "-b:v",
            "0",
            "-pix_fmt",
            pix_out,
            "-auto-alt-ref",
            "0",
            str(out),
        ]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        assert proc.stdin is not None
        try:
            for frame in frames:
                img = render_frame(dataset, frame, rcfg)
                img = img.convert("RGBA") if rcfg.transparent else img.convert("RGB")
                proc.stdin.write(img.tobytes())
            proc.stdin.close()
            stderr = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
            ret = proc.wait()
            if ret != 0:
                raise RuntimeError(f"FFmpeg WebM export failed (exit {ret}): {stderr[-500:]}")
        finally:
            if proc.stdin and not proc.stdin.closed:
                proc.stdin.close()
        return final


def export_auto(
    dataset: RaceDataset,
    output_path: str | Path,
    *,
    sim_config: SimulationConfig | None = None,
    render_config: RenderConfig | None = None,
    progress: float = 1.0,
) -> Path:
    """Dispatch export format by output file extension (.png, .gif, .mp4, .webm)."""
    ext = Path(output_path).suffix.lower()
    if ext == ".png":
        return export_png(dataset, output_path, sim_config=sim_config, render_config=render_config, progress=progress)
    if ext == ".gif":
        return export_gif(dataset, output_path, sim_config=sim_config, render_config=render_config)
    if ext == ".mp4":
        return export_mp4(dataset, output_path, sim_config=sim_config, render_config=render_config)
    if ext == ".webm":
        return export_webm(dataset, output_path, sim_config=sim_config, render_config=render_config)
    raise ValueError(f"Unsupported output extension '{ext}'. Use .png, .gif, .mp4, or .webm.")
