"""Built-in curated sample datasets for economics, history, and technology channels."""

from __future__ import annotations

import numpy as np

from .data import Milestone, RaceDataset


def sample_world_gdp() -> RaceDataset:
    """World Nominal GDP Top Economies (1960–2025, Trillions USD)."""
    years = [1960, 1965, 1970, 1975, 1980, 1985, 1990, 1995, 2000, 2005, 2010, 2015, 2020, 2023, 2025]
    series: dict[str, tuple[str, list[float]]] = {
        "United States": ("Americas", [0.54, 0.74, 1.07, 1.68, 2.86, 4.34, 5.96, 7.64, 10.25, 13.04, 15.05, 18.21, 21.06, 27.36, 30.34]),
        "China": ("Asia-Pacific", [0.06, 0.07, 0.09, 0.16, 0.19, 0.31, 0.36, 0.73, 1.21, 2.29, 6.09, 11.06, 14.69, 17.79, 19.53]),
        "Germany": ("Europe", [0.08, 0.13, 0.22, 0.49, 0.95, 0.73, 1.77, 2.59, 1.95, 2.86, 3.40, 3.36, 3.89, 4.46, 4.92]),
        "Japan": ("Asia-Pacific", [0.04, 0.09, 0.21, 0.52, 1.11, 1.40, 3.13, 5.55, 4.97, 4.83, 5.76, 4.44, 5.05, 4.21, 4.39]),
        "India": ("Asia-Pacific", [0.04, 0.06, 0.06, 0.10, 0.19, 0.23, 0.32, 0.36, 0.47, 0.82, 1.68, 2.10, 2.67, 3.55, 4.27]),
        "United Kingdom": ("Europe", [0.07, 0.10, 0.13, 0.24, 0.56, 0.49, 1.09, 1.35, 1.66, 2.54, 2.49, 2.93, 2.70, 3.34, 3.73]),
        "France": ("Europe", [0.06, 0.10, 0.15, 0.36, 0.70, 0.55, 1.27, 1.60, 1.37, 2.20, 2.65, 2.44, 2.63, 3.03, 3.28]),
        "Italy": ("Europe", [0.04, 0.07, 0.11, 0.23, 0.48, 0.45, 1.18, 1.17, 1.15, 1.86, 2.13, 1.84, 1.89, 2.25, 2.46]),
        "Canada": ("Americas", [0.04, 0.05, 0.09, 0.17, 0.27, 0.36, 0.59, 0.60, 0.74, 1.17, 1.62, 1.56, 1.65, 2.14, 2.33]),
        "Brazil": ("Americas", [0.02, 0.02, 0.04, 0.12, 0.24, 0.22, 0.46, 0.77, 0.66, 0.89, 2.21, 1.80, 1.45, 2.17, 2.31]),
        "Russia": ("Europe", [0.05, 0.08, 0.12, 0.21, 0.35, 0.41, 0.52, 0.40, 0.26, 0.76, 1.52, 1.36, 1.49, 2.02, 2.18]),
        "South Korea": ("Asia-Pacific", [0.01, 0.01, 0.01, 0.02, 0.06, 0.10, 0.28, 0.56, 0.58, 0.93, 1.14, 1.47, 1.64, 1.71, 1.95]),
    }

    names = list(series.keys())
    categories = {k: v[0] for k, v in series.items()}
    values = np.asarray([series[n][1] for n in names], dtype=np.float64).T

    milestones = [
        Milestone(1971.0, "Bretton Woods Ends", "Gold convertibility suspended; floating currencies begin", "1971"),
        Milestone(1985.0, "Plaza Accord", "Yen doubles as Japan climbs to #2 global economy", "1985"),
        Milestone(2001.0, "China Joins WTO", "Export industrialization accelerates China's rise", "2001"),
        Milestone(2010.0, "China Overtakes Japan", "China becomes the world's second-largest economy", "2010"),
        Milestone(2020.0, "COVID-19 Shock", "Global output dips before massive fiscal rebound", "2020"),
        Milestone(2023.0, "India Enters Top 5", "India overtakes the UK in nominal GDP", "2023"),
    ]

    return RaceDataset(
        periods=[float(y) for y in years],
        period_labels=[str(y) for y in years],
        names=names,
        values=values,
        categories=categories,
        milestones=milestones,
        title="World's Largest Economies by Nominal GDP",
        subtitle="Annual nominal GDP in trillions of current US dollars (1960–2025)",
        source="Source: World Bank / IMF Historical Estimates",
        value_prefix="$",
        value_suffix="T",
        value_decimals=2,
        total_label="Top-12 Combined",
    )


def sample_historical_empires() -> RaceDataset:
    """Historical Empires Population (1500–1914, Millions)."""
    years = [1500, 1550, 1600, 1650, 1700, 1750, 1800, 1850, 1880, 1900, 1914]
    series: dict[str, tuple[str, list[float]]] = {
        "Ming / Qing China": ("East Asia", [103.0, 120.0, 150.0, 123.0, 150.0, 225.0, 320.0, 412.0, 368.0, 400.0, 430.0]),
        "British Empire": ("Europe", [4.5, 5.2, 6.4, 8.0, 10.5, 14.0, 115.0, 225.0, 310.0, 390.0, 445.0]),
        "Mughal Empire": ("South Asia", [42.0, 75.0, 115.0, 140.0, 158.0, 95.0, 18.0, 4.0, 0.0, 0.0, 0.0]),
        "Russian Empire": ("Europe", [7.0, 9.5, 12.0, 14.5, 17.5, 24.0, 37.0, 68.0, 98.0, 132.0, 171.0]),
        "French Empire": ("Europe", [16.5, 18.0, 20.0, 21.0, 22.0, 25.0, 29.0, 39.0, 48.0, 78.0, 95.0]),
        "Spanish Empire": ("Europe", [15.0, 22.0, 26.0, 24.0, 23.0, 26.0, 28.0, 19.0, 23.0, 19.0, 21.0]),
        "Ottoman Empire": ("Middle East", [14.0, 22.0, 28.0, 30.0, 29.0, 28.0, 26.0, 35.0, 32.0, 28.0, 24.0]),
        "German Empire": ("Europe", [12.0, 13.5, 16.0, 12.5, 15.0, 18.0, 23.0, 35.0, 45.0, 68.0, 79.0]),
        "Austro-Hungarian": ("Europe", [10.0, 12.0, 14.0, 15.0, 18.0, 21.0, 25.0, 36.0, 41.0, 47.0, 52.0]),
        "Japanese Empire": ("East Asia", [15.4, 17.0, 18.5, 23.0, 27.0, 29.0, 30.0, 32.0, 37.0, 47.0, 69.0]),
        "Dutch Empire": ("Europe", [1.5, 2.0, 3.0, 5.5, 7.5, 10.0, 14.0, 26.0, 35.0, 43.0, 50.0]),
    }

    names = list(series.keys())
    categories = {k: v[0] for k, v in series.items()}
    values = np.asarray([series[n][1] for n in names], dtype=np.float64).T

    milestones = [
        Milestone(1644.0, "Qing Dynasty Founded", "Manchu conquest unifies China; rapid demographic expansion", "1644"),
        Milestone(1757.0, "Battle of Plassey", "British East India Company gains control of Bengal", "1757"),
        Milestone(1858.0, "British Raj Established", "Direct Crown rule brings India into the British Empire", "1858"),
        Milestone(1884.0, "Berlin Conference", "European powers partition Africa; imperial peak approaches", "1884"),
    ]

    return RaceDataset(
        periods=[float(y) for y in years],
        period_labels=[str(y) for y in years],
        names=names,
        values=values,
        categories=categories,
        milestones=milestones,
        title="Most Populous Empires in Modern History",
        subtitle="Estimated imperial population in millions (1500–1914)",
        source="Source: Maddison Project & Historical Demography Compilations",
        value_prefix="",
        value_suffix="M",
        value_decimals=0,
        total_label="Combined Population",
    )


def sample_tech_market_cap() -> RaceDataset:
    """Global Tech Giants by Market Capitalization (2000–2025, Billions USD)."""
    years = [2000, 2003, 2006, 2009, 2012, 2015, 2018, 2020, 2022, 2023, 2024, 2025]
    series: dict[str, tuple[str, list[float]]] = {
        "Apple": ("Consumer Tech", [5.0, 8.0, 73.0, 190.0, 500.0, 584.0, 749.0, 2255.0, 2067.0, 2994.0, 3780.0, 3620.0]),
        "Microsoft": ("Cloud & OS", [231.0, 295.0, 294.0, 271.0, 225.0, 443.0, 780.0, 1681.0, 1787.0, 2795.0, 3130.0, 3380.0]),
        "NVIDIA": ("Semiconductors", [2.5, 4.0, 13.0, 10.0, 7.6, 17.7, 81.0, 323.0, 364.0, 1223.0, 3280.0, 3550.0]),
        "Alphabet": ("Internet & Social", [0.0, 0.0, 142.0, 197.0, 233.0, 528.0, 723.0, 1185.0, 1145.0, 1756.0, 2310.0, 2450.0]),
        "Amazon": ("E-Commerce", [5.5, 21.0, 16.0, 58.0, 114.0, 318.0, 737.0, 1634.0, 857.0, 1570.0, 2290.0, 2380.0]),
        "Meta": ("Internet & Social", [0.0, 0.0, 0.0, 0.0, 58.0, 296.0, 375.0, 778.0, 320.0, 910.0, 1480.0, 1690.0]),
        "TSMC": ("Semiconductors", [38.0, 42.0, 56.0, 59.0, 89.0, 118.0, 189.0, 565.0, 386.0, 539.0, 1020.0, 1140.0]),
        "Broadcom": ("Semiconductors", [19.0, 11.0, 18.0, 16.0, 19.0, 41.0, 104.0, 178.0, 233.0, 522.0, 1080.0, 1090.0]),
        "Oracle": ("Cloud & OS", [163.0, 69.0, 89.0, 123.0, 160.0, 154.0, 162.0, 195.0, 220.0, 289.0, 465.0, 510.0]),
        "IBM": ("Cloud & OS", [150.0, 160.0, 147.0, 172.0, 216.0, 134.0, 103.0, 112.0, 127.0, 149.0, 204.0, 235.0]),
        "Intel": ("Semiconductors", [202.0, 208.0, 117.0, 113.0, 103.0, 163.0, 214.0, 204.0, 109.0, 212.0, 86.0, 98.0]),
        "Cisco": ("Cloud & OS", [275.0, 167.0, 166.0, 138.0, 104.0, 138.0, 195.0, 189.0, 195.0, 205.0, 235.0, 250.0]),
    }

    names = list(series.keys())
    categories = {k: v[0] for k, v in series.items()}
    values = np.asarray([series[n][1] for n in names], dtype=np.float64).T

    milestones = [
        Milestone(2007.0, "iPhone Unveiled", "Mobile computing sparks Apple's multi-trillion ascent", "2007"),
        Milestone(2015.0, "Hyperscale Cloud", "AWS & Azure turn cloud infrastructure into profit engines", "2015"),
        Milestone(2020.0, "Pandemic Digital Surge", "Big Tech valuations cross $2T on remote-work demand", "2020"),
        Milestone(2023.0, "Generative AI Boom", "NVIDIA joins the $1T+ club on data-center GPU demand", "2023"),
        Milestone(2024.0, "NVIDIA Tops $3T", "AI compute rally vaults semiconductors to the summit", "2024"),
    ]

    return RaceDataset(
        periods=[float(y) for y in years],
        period_labels=[str(y) for y in years],
        names=names,
        values=values,
        categories=categories,
        milestones=milestones,
        title="Global Tech Giants by Market Capitalization",
        subtitle="Year-end equity market value in billions of US dollars (2000–2025)",
        source="Source: Public Equity Market Historical Data",
        value_prefix="$",
        value_suffix="B",
        value_decimals=0,
        total_label="Top-12 Combined",
    )


SAMPLES = {
    "world-gdp": sample_world_gdp,
    "historical-empires": sample_historical_empires,
    "tech-market-cap": sample_tech_market_cap,
}


def get_sample(name: str) -> RaceDataset:
    key = name.strip().lower()
    if key not in SAMPLES:
        available = ", ".join(sorted(SAMPLES))
        raise KeyError(f"Unknown sample '{name}'. Available samples: {available}")
    return SAMPLES[key]()


def list_samples() -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for key, fn in SAMPLES.items():
        ds = fn()
        out.append((key, f"{ds.title} ({ds.period_labels[0]}–{ds.period_labels[-1]})"))
    return out
