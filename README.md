# barrace

Broadcast-grade **animated bar-chart race** renderer for YouTube data, economics, and history channels — standalone Python CLI, library, and local Web UI (`barrace studio`), 100% CPU-only.

![barrace animated demo](docs/demo.gif)

## Features

- **Flexible Data Input**: Wide CSV (`period,USA,China,...`), Long CSV (`period,name,value,category`), and structured or record-array JSON — plus 3 curated built-in sample datasets (`world-gdp`, `historical-empires`, `tech-market-cap`).
- **Smooth Broadcast Physics**:
  - Monotone cubic Hermite spline (Fritsch–Carlson / PCHIP) value interpolation with zero overshoot or ringing
  - Spring-damped vertical rank-swap motion so overtaking bars glide cleanly past each other
  - Smoothly auto-scaling x-axis with dynamic nice-number gridlines that cross-fade without popping
  - Animated rolling total counter, large subtle period/year watermark, and optional milestone event callout banners
- **4 Editorial & Broadcast Themes**:
  - `ft-salmon` — Financial Times salmon paper with claret rule and serif headlines
  - `economist-red` — Clean editorial white canvas with iconic red top bar and crisp data ink
  - `bloomberg-dark` — High-contrast obsidian terminal dark theme with amber accents and tabular monospace
  - `vox-bold` — High-energy YouTube explainer aesthetic with yellow highlight accents
- **Broadcast Exports**: 2× supersampled PNG frames, palette-optimized animated GIF, H.264 MP4 (`1080p`, `720p`, `9:16` vertical, `1:1` square), and transparent-alpha VP9 WebM via FFmpeg.
- **Local Studio UI**: Launch `barrace studio` for a clean dark-mode browser editor with live CSV/JSON editing, theme switching, frame scrubbing, and one-click export.

## Theme & Milestone Showcase

![barrace proof sheet](docs/proof-sheet.png)

## Installation

```bash
pip install -e .
```

FFmpeg (`ffmpeg` on `PATH`) is used for MP4, transparent WebM, and high-quality 2-pass GIF export.

## Quickstart CLI

```bash
# Render an animated GIF from a built-in sample
barrace render --sample world-gdp -o gdp-race.gif --theme ft-salmon --resolution 720p --fps 15 --duration 10

# Render a 1080p 30fps MP4 with Bloomberg Dark theme
barrace render --sample tech-market-cap -o tech-cap.mp4 --theme bloomberg-dark --resolution 1080p --fps 30 --duration 14

# Render a 9:16 vertical Shorts/Reels transparent WebM overlay
barrace render -i my-data.csv -o overlay.webm --theme vox-bold --resolution 9:16 --transparent

# List built-in samples and themes
barrace samples
barrace themes

# Launch the local dark-mode Web UI
barrace studio --port 8765
```

### Inspect a rank change

At 62% of the GDP example, China and Italy trade places. Export the crossing
with the same active timeline as the video.

```bash
barrace render --sample world-gdp --resolution 1280x720 --fps 30 --duration 12 --progress 0.62 -o crossing.png
python -m pytest -q tests/test_readable_swaps.py
```

A bar, its rank, its name and its value move together. When rows would
overlap, the renderer moves them apart and leaves room for both labels.
At the instant the rows cross they exchange order. The simulation keeps its
original spring coordinates, interpolated values and totals. When an entry
and an exit compete for the last slot, the higher current rank wins.

Studio uses the selected frame rate for both previews and exports. The
preview can use fewer pixels. The final hold adds time to the video only.
For a small frame, reduce `--top-n` until the type is readable. The built-in
datasets are examples. Verify the data and sources before publication.

## Python API

```python
from barrace import RenderConfig, SimulationConfig, export_mp4, get_sample

dataset = get_sample("historical-empires")
export_mp4(
    dataset,
    "empires.mp4",
    sim_config=SimulationConfig(fps=30, duration=14.0, hold_end=1.5, top_n=10),
    render_config=RenderConfig(width=1920, height=1080, theme="economist-red", top_n=10),
)
```

## Data Formats

**Long CSV** (`period,name,value,category`):
```csv
period,name,value,category
2000,United States,10.25,Americas
2000,Japan,4.97,Asia-Pacific
2010,United States,15.05,Americas
2010,China,6.09,Asia-Pacific
```

**Wide CSV** (`period,EntityA,EntityB,...`):
```csv
year,United States,China,Japan
2000,10.25,1.21,4.97
2010,15.05,6.09,5.76
```

**JSON**: Supports either an array of `{period, name, value, category}` objects or a structured object with `title`, `subtitle`, `source`, `periods`, `series`, and `milestones`. Run `barrace samples --dump world-gdp` to see the full schema.

### Time and totals

Use a single period format in each race. The importer orders the observations
by time and keeps each row of values with its label. The same rules apply
to CSV, JSON records and structured JSON.

| Example periods | Spacing and display between observations |
| --- | --- |
| `2000`, `2010` or `1500 CE`, `1550 CE` | Numeric distance, with intervening integer years |
| `2024 Q4`, `2025 Q2` | Equal quarters, including `2025 Q1` |
| `2024-11`, `2025-01` | Equal months, including `2024-12` |
| `2024-02-28`, `2024-03-01` | Calendar days, including leap day |
| `2024-12-31T23:59:50Z`, `2025-01-01T00:00:10Z` | Elapsed seconds. Use ISO times with minutes or whole seconds. Supply a UTC offset on every timestamp or on none. Intermediate offset-aware labels use UTC. |
| `Pilot`, `Launch`, `Review` | Text labels use first appearance and equal spacing |

The original label appears at each observation. Intermediate calendar labels
are rounded to the closest unit. Do not mix text and calendar periods or
repeat a time in a wide table, even with different spellings. A JSON
milestone uses a `period` from the same timeline. Give it an optional
`period_label` to change the caption. Text milestones must match an existing
label.

In long CSV or JSON records, repeated rows for one period and name **add
together**. Consolidate revisions before import. In this example, Delta
starts at 10 and reaches 20. Echo is absent in Q2, so its contribution
there is zero.

```csv
period,name,value,category
2024 Q2,Delta,20,North
2024 Q1,Delta,3,North
2024 Q1,Delta,7,North
2024 Q1,Echo,"1,000",South
```

Use unique column names and series names. A name must stay in the same
category. A blank value in an existing record is an error. Enter `0` for an
observed zero. Values must be finite and non-negative. Quote CSV values
containing thousands separators. Use a decimal point. A leading `$` or
trailing `%` is decoration, so `1.25%` imports as `1.25`. The data uses
double-precision numbers. Use `value_decimals` for display rounding.
The CSV and JSON serializers retain the underlying values.

The PNG `--progress` fraction and Studio preview select the nearest frame
on the active timeline. A final hold only affects the movie. If you import
a file with `load_dataset` or `barrace render -i`, the exporters reject that
file and its hard links as destinations. For data parsed from text, choose
a separate output path yourself.

Run `python -m pytest -q tests/test_time_and_records.py` for synthetic
timeline, totals and file preservation checks.

## License

MIT License — Copyright (c) 2026 proofgauge.

## Replacing an existing export

For bar chart race frames and movies, choose a regular file in a writable directory with enough room for a new copy. The exporter prepares the replacement beside the destination. It only replaces the previous file after a successful write and a nonempty result. Symlinks and directory destinations are rejected for these file outputs. A nonempty file can still contain invalid media.

For the Pillow animation path, delays now use rounded cumulative GIF clock ticks (10 ms). A one-second 30 fps animation gets 1000 ms of encoded delays instead of 900 ms. Use a positive rate up to 100 fps. Players can still apply their own minimum delays.

Covered entry points include `export_png`, `export_gif`, `export_mp4`, `export_webm`. Run `python -m pytest -q tests/test_output_commit.py` to exercise interrupted and successful writes.

## Interrupted exports

MP4 and WebM writers check frame dimensions and counts before publishing the output. A rendering exception or keyboard interrupt stops the encoder and leaves any existing export in place. Diagnostics go to a temporary file while frames are sent, so a full error pipe cannot block the render. Only the final 2 KiB are included in encoder errors. Allow space on the temporary volume for logs.

### Encoder time limit

The streaming FFmpeg writer allows 300 seconds for each frame write and
another 300 seconds for the final flush and encoder exit. Rendering time
between writes does not consume this allowance. If the encoder stops reading
or fails to exit in time, the writer stops it and preserves the previous
output. The error identifies the frame or finalization step.

Set `BARRACE_ENCODER_TIMEOUT` to a positive number of seconds up to 86400
before starting the process to change this limit. Slow storage and long
finalization steps may need a larger allowance. This setting applies to
the streaming writer only.

### Small screens

At widths up to 800 pixels, use the Settings and Preview links to switch between the editor and preview on one scrolling page. Resizing the page leaves the export dimensions unchanged.

To check the layout locally, start `barrace studio` on the loopback address.
With Node.js, Playwright and Chromium installed, run the command below in a
second terminal. Set `STUDIO_URL` to the local URL printed by Studio.
The test checks the actual page at eight widths from 320 to 1280 pixels.
Playwright is only needed for this test.

```sh
node tests/check-studio.cjs "$STUDIO_URL"
```

The layout check defaults to Chromium. To check the same page in another
installed Playwright browser, set `STUDIO_BROWSER` to `firefox` or `webkit`.
The test waits for each viewport resize before measuring the page.
