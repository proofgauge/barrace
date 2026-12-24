"""Tests for export pipeline (PNG, GIF, MP4, WebM), CLI commands, and local studio HTTP server."""

from __future__ import annotations

import json
import threading
import urllib.request
from pathlib import Path

import pytest

from barrace.cli import main
from barrace.data import to_json
from barrace.export import export_auto, export_gif, export_mp4, export_png, export_webm
from barrace.physics import SimulationConfig
from barrace.renderer import RenderConfig
from barrace.samples import get_sample
from barrace.studio import create_studio_server


def test_export_png(tmp_path: Path) -> None:
    ds = get_sample("world-gdp")
    out = export_png(
        ds,
        tmp_path / "frame.png",
        sim_config=SimulationConfig(fps=10, duration=2.0, hold_end=0.0, top_n=6),
        render_config=RenderConfig(width=480, height=270, theme="ft-salmon", top_n=6, supersample=1),
        progress=0.8,
    )
    assert out.is_file()
    assert out.stat().st_size > 2000


def test_export_gif(tmp_path: Path) -> None:
    ds = get_sample("world-gdp")
    out = export_gif(
        ds,
        tmp_path / "race.gif",
        sim_config=SimulationConfig(fps=8, duration=1.0, hold_end=0.25, top_n=6),
        render_config=RenderConfig(width=480, height=270, theme="economist-red", top_n=6, supersample=1),
    )
    assert out.is_file()
    assert out.read_bytes()[:6] in (b"GIF89a", b"GIF87a")


def test_export_mp4(tmp_path: Path) -> None:
    ds = get_sample("tech-market-cap")
    out = export_mp4(
        ds,
        tmp_path / "race.mp4",
        sim_config=SimulationConfig(fps=10, duration=1.0, hold_end=0.2, top_n=6),
        render_config=RenderConfig(width=480, height=270, theme="bloomberg-dark", top_n=6, supersample=1),
    )
    assert out.is_file()
    assert out.stat().st_size > 3000


def test_export_transparent_webm(tmp_path: Path) -> None:
    ds = get_sample("historical-empires")
    out = export_webm(
        ds,
        tmp_path / "race.webm",
        sim_config=SimulationConfig(fps=10, duration=0.8, hold_end=0.2, top_n=5),
        render_config=RenderConfig(width=480, height=270, theme="vox-bold", top_n=5, supersample=1, transparent=True),
    )
    assert out.is_file()
    assert out.stat().st_size > 1500


def test_export_auto_unsupported_extension(tmp_path: Path) -> None:
    ds = get_sample("world-gdp")
    with pytest.raises(ValueError, match="Unsupported output extension"):
        export_auto(ds, tmp_path / "bad.avi")


def test_cli_themes_and_samples(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["themes"]) == 0
    out = capsys.readouterr().out
    assert "ft-salmon" in out
    assert "bloomberg-dark" in out

    assert main(["samples"]) == 0
    out2 = capsys.readouterr().out
    assert "world-gdp" in out2
    assert "historical-empires" in out2


def test_cli_render_png(tmp_path: Path) -> None:
    out_file = tmp_path / "cli-out.png"
    rc = main([
        "render",
        "--sample",
        "world-gdp",
        "-o",
        str(out_file),
        "--theme",
        "ft-salmon",
        "--resolution",
        "640x360",
        "--duration",
        "2",
        "--fps",
        "10",
        "--supersample",
        "1",
    ])
    assert rc == 0
    assert out_file.is_file()


def test_studio_server_endpoints() -> None:
    server = create_studio_server("127.0.0.1", 0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        # GET /
        with urllib.request.urlopen(f"{base}/") as resp:
            assert resp.status == 200
            html = resp.read().decode("utf-8")
            assert "barrace studio" in html

        # GET /api/meta
        with urllib.request.urlopen(f"{base}/api/meta") as resp:
            meta = json.loads(resp.read().decode("utf-8"))
            assert len(meta["themes"]) == 4
            assert len(meta["samples"]) >= 3

        # POST /api/frame
        ds_json = to_json(get_sample("world-gdp"))
        req = urllib.request.Request(
            f"{base}/api/frame",
            data=json.dumps({
                "data": ds_json,
                "theme": "bloomberg-dark",
                "resolution": "720p",
                "top_n": 6,
                "duration": 2.0,
                "fps": 10,
                "progress": 0.75,
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req) as resp:
            assert resp.status == 200
            png_bytes = resp.read()
            assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n"
    finally:
        server.shutdown()
        server.server_close()
