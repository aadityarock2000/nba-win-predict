"""Illustrations drawn from data: team jerseys and the validation timeline."""

from __future__ import annotations

from urllib.parse import quote

import theme
from nbawin.config import season_label

# Main jersey colour and trim. Colours only: team logos are trademarks.
KITS = {
    "ATL": ("#C8102E", "#FDB927"), "BOS": ("#007A33", "#FFFFFF"), "BKN": ("#1C1C1E", "#FFFFFF"),
    "CHA": ("#1D8CAB", "#6A5BC2"), "CHI": ("#CE1141", "#1C1C1E"), "CLE": ("#860038", "#FDBB30"),
    "DAL": ("#0053BC", "#B8C4CA"), "DEN": ("#1D428A", "#FEC524"), "DET": ("#1D42BA", "#C8102E"),
    "GSW": ("#1D428A", "#FFC72C"), "HOU": ("#CE1141", "#C4CED4"), "IND": ("#FDBB30", "#002D62"),
    "LAC": ("#C8102E", "#1D428A"), "LAL": ("#FDB927", "#552583"), "MEM": ("#5D76A9", "#12173F"),
    "MIA": ("#98002E", "#F9A01B"), "MIL": ("#00471B", "#EEE1C6"), "MIN": ("#236192", "#78BE20"),
    "NOP": ("#85714D", "#0C2340"), "NYK": ("#006BB6", "#F58426"), "OKC": ("#007AC1", "#EF3B24"),
    "ORL": ("#0077C0", "#C4CED4"), "PHI": ("#006BB6", "#ED174C"), "PHX": ("#5A2D91", "#E56020"),
    "POR": ("#E03A3E", "#1C1C1E"), "SAC": ("#5A2D81", "#C4CED4"), "SAS": ("#C4CED4", "#1C1C1E"),
    "TOR": ("#CE1141", "#1C1C1E"), "UTA": ("#4B2E83", "#F9A01B"), "WAS": ("#E31837", "#002B5C"),
}  # fmt: skip


def _ink_on(colour: str) -> str:
    r, g, b = (int(colour[i : i + 2], 16) for i in (1, 3, 5))
    return "#10182B" if 0.299 * r + 0.587 * g + 0.114 * b > 150 else "#FFFFFF"


def jersey(team: str) -> str:
    """A jersey in team colours, as a CSS ``url(...)`` value."""
    body, trim = KITS[team]
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 112">'
        f'<path d="M27 4 C28 26 25 38 11 46 L11 106 Q50 113 89 106 L89 46 C75 38 72 26 73 4 '
        f'L62 4 C62 26 38 26 38 4 Z" fill="{body}" stroke="{trim}" stroke-width="4" '
        'stroke-linejoin="round"/>'
        '<path d="M70 40 C74 60 72 84 76 107 Q83 107 87 105 L87 47 C80 43 74 40 72 30 Z" '
        'fill="#000" opacity=".16"/>'
        f'<text x="49" y="76" text-anchor="middle" font-family="Arial Narrow, Arial, sans-serif" '
        f'font-weight="700" font-size="25" fill="{_ink_on(body)}">{team}</text></svg>'
    )
    return f"url(data:image/svg+xml,{quote(svg)})"


def jerseys(away: str, home: str) -> str:
    """Team-coloured pictures behind the team cards and the picker's tiles."""
    cards = {"card_away": away, "card_home": home} | {f"tile_{t}": t for t in KITS}
    rules = "".join(
        f".st-key-{key} button {{ background-image: {jersey(t)} !important; }}"
        for key, t in cards.items()
    )
    return f"<style>{rules}</style>"


def pipeline() -> str:
    """The four stages from raw results to a win chance, each with a small drawing."""
    ink, line = theme.INK, theme.SERIES[0]
    board = (
        f'<rect x="4" y="8" width="40" height="28" rx="3" fill="none" stroke="{ink}" '
        f'stroke-width="2"/><path d="M24 8v28" stroke="{ink}" stroke-width="2"/>'
        f'<text x="14" y="27" text-anchor="middle" font-size="11" fill="{ink}">98</text>'
        f'<text x="34" y="27" text-anchor="middle" font-size="11" fill="{line}">104</text>'
    )
    bars = "".join(
        f'<rect x="{6 + 10 * i}" y="{38 - h}" width="7" height="{h}" rx="1.5" fill="{c}"/>'
        for i, (h, c) in enumerate(((12, ink), (20, ink), (16, ink), (30, line)))
    )
    tree = (
        f'<path d="M24 12L12 24M24 12L36 24M12 24L6 36M12 24L18 36M36 24L30 36M36 24L42 36" '
        f'stroke="{ink}" stroke-width="2"/><circle cx="24" cy="11" r="4.5" fill="{line}"/>'
        + "".join(
            f'<circle cx="{x}" cy="{y}" r="3.5" fill="{ink}"/>'
            for x, y in ((12, 24), (36, 24), (6, 37), (18, 37), (30, 37), (42, 37))
        )
    )
    tug = (
        f'<path d="M3 24H45" stroke="{ink}" stroke-width="3"/><path d="M24 14V34" stroke="{ink}" '
        f'stroke-width="2"/><rect x="30" y="16" width="9" height="16" rx="3" fill="{theme.HOME}"/>'
    )
    steps = (
        (board, "Collect", "Final scores and the schedule arrive every morning."),
        (bars, "Measure", "Each team gets a strength rating, recent form and days of rest."),
        (tree, "Learn", "Two models study how those numbers led to past wins."),
        (tug, "Predict", "Their average becomes the win chance you see."),
    )
    items = "".join(
        f'<li><svg viewBox="0 0 48 44" aria-hidden="true">{art}</svg>'
        f"<div><b>{name}</b><span>{text}</span></div></li>"
        for art, name, text in steps
    )
    return f'<ol class="pipe">{items}</ol>'


def timeline(first: int, validation: list[int], test: int, live: int) -> str:
    """How each season was used. The model is never scored on a season it learned from."""
    cells = []
    for season in range(first, live + 1):
        if season == first:
            css, label = "warm", "Warm-up"
        elif season < validation[0]:
            css, label = "learn", "Learn"
        elif season in validation:
            css, label = "pick", "Choose model"
        elif season == test:
            css, label = "exam", "Final exam"
        else:
            css, label = "live", "Live now"
        cells.append(f'<div class="{css}"><b>{season_label(season)}</b><span>{label}</span></div>')
    return f'<div class="years">{"".join(cells)}</div>'
