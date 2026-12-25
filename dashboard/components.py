"""HTML fragments. Everything is emitted on one line so markdown leaves it alone."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import date
from html import escape

from nbawin.features.build import TeamProfile
from nbawin.teams import TEAMS


def day(d: date) -> str:
    return f"{d:%b} {d.day}, {d.year}"


def signed(value: float, digits: int = 1) -> str:
    text = f"{value:+.{digits}f}"
    if float(text) == 0:
        return text[1:]
    return text.replace("-", "\N{MINUS SIGN}")


def team_name(team: str) -> str:
    """Full name on wide screens, tricode on phones."""
    return f'<span class="long">{TEAMS[team]}</span><span class="short">{team}</span>'


def percent_pair(p_home: float) -> tuple[str, str]:
    """Away and home percentages that always add up to 100.0."""
    home = round(100 * p_home, 1)
    return f"{100 - home:.1f}", f"{home:.1f}"


def rope(p_home: float, *, mini: bool = False, baseline: float | None = None) -> str:
    """The rope: the knot sits at the home probability, so it moves toward the likelier winner."""
    x = 100 * p_home
    c = "var(--home)" if p_home >= 0.5 else "var(--away)"
    away, home = percent_pair(p_home)
    ghost = f'<div class="ghost" style="left:{100 * baseline:.2f}%"></div>' if baseline else ""
    twist = 0 if mini else x - 100
    return (
        f'<div class="{"mini" if mini else "tug"}" role="img" '
        f'aria-label="Win probability: away {away}%, home {home}%">'
        f'<div class="rope"><i style="left:{twist:.2f}%"></i></div>'
        f'<div class="pull" style="left:{min(x, 50):.2f}%;width:{abs(x - 50):.2f}%;'
        f'background-color:{c}"></div>'
        f'<div class="centre"></div>'
        f'<div class="knot" style="left:{x:.2f}%;background-color:{c}"></div>{ghost}</div>'
    )


def hero(away: str, home: str, p_home: float, p_actual: float, *, edited: bool) -> str:
    away_pct, home_pct = percent_pair(p_home)

    def end(team: str, role: str, pct: str, trailing: bool) -> str:
        return (
            f'<div class="end{" trail" if trailing else ""}">'
            f'<div class="role" style="--c:var(--{role.lower()})">{role}</div>'
            f'<div class="who">{TEAMS[team]}</div>'
            f'<div class="pct">{pct}<small>%</small></div></div>'
        )

    lead, p = (home, p_home) if p_home >= 0.5 else (away, 1 - p_home)
    if p < 0.525:
        verdict = "Close to a coin flip"
    elif p < 0.95:
        verdict = f"{team_name(lead)} would win about {round(10 * p)} of 10 games like this"
    else:
        verdict = f"{team_name(lead)} would win nearly every game like this"
    if edited:
        moved = round(100 * p_home, 1) - round(100 * p_actual, 1)
        gainer = home if moved >= 0 else away
        delta = f"{gainer} {signed(abs(moved))} pts <span>vs. actual (dashed line)</span>"
    else:
        delta = "<span>Both teams as they stand</span>"
    return (
        '<div class="ends">'
        + end(away, "Away", away_pct, p_home > 0.5)
        + end(home, "Home", home_pct, p_home < 0.5)
        + "</div>"
        + rope(p_home, baseline=p_actual if edited else None)
        + '<div class="scale"><span>100%</span><span>75%</span><span>Even</span>'
        "<span>75%</span><span>100%</span></div>"
        f'<div class="verdict"><div>{verdict}</div><div class="delta">{delta}</div></div>'
    )


def table(
    head: Sequence[str],
    rows: Iterable[Sequence[str]],
    *,
    css: str = "grid",
    left: tuple[int, ...] = (0,),
    on: int | None = None,
) -> str:
    """Plain table; ``left`` columns hold text, ``on`` is the highlighted row."""

    def cells(tag: str, row: Sequence[str]) -> str:
        opening = [f'<{tag} class="l">' if i in left else f"<{tag}>" for i in range(len(row))]
        return "".join(f"{o}{c}</{tag}>" for o, c in zip(opening, row, strict=True))

    body = "".join(
        ('<tr class="on">' if i == on else "<tr>") + cells("td", row) + "</tr>"
        for i, row in enumerate(rows)
    )
    header = f"<thead><tr>{cells('th', head)}</tr></thead>" if any(head) else ""
    return f'<div class="scroll"><table class="{css}">{header}<tbody>{body}</tbody></table></div>'


def tape(
    now: tuple[TeamProfile, TeamProfile],
    actual: tuple[TeamProfile, TeamProfile],
    edits: tuple[dict, dict],
) -> str:
    """Side-by-side comparison. Each pair is (away, home); ``edits`` are the slider overrides."""

    def cell(i: int, field: str, text: str, needs_games: bool = True) -> str:
        if field in edits[i]:
            return f'<span class="edited" title="Changed with a slider">{text}</span>'
        if needs_games and not actual[i].games_played:
            return '<span class="dim">&ndash;</span>'
        return text

    def row(label: str, field: str, show, needs_games: bool = True) -> tuple[str, str, str]:
        away, home = (cell(i, field, show(p), needs_games) for i, p in enumerate(now))
        return away, label, home

    record = [f"{p.wins}-{p.games_played - p.wins}" for p in actual]
    venue = [signed(now[0].away_margin), signed(now[1].home_margin)]
    rows = [
        (record[0], "Record", record[1]),
        row("Elo rating", "elo", lambda p: f"{p.elo:.0f}", False),
        row("Average margin, last 10", "form_margin", lambda p: signed(p.form_margin)),
        row("Games won, last 10", "form_win_pct", lambda p: f"{p.form_win_pct:.0%}"),
        row("Average margin, season", "season_margin", lambda p: signed(p.season_margin)),
        (cell(0, "", venue[0]), "Margin on the road / at home", cell(1, "", venue[1])),
        row("Full days of rest", "rest_days",
            lambda p: "4+" if p.rest_days >= 4 else str(p.rest_days), False),
        row("Games in the last 7 days", "games_last_7", lambda p: str(p.games_last_7), False),
    ]  # fmt: skip
    head = (team_name(now[0].team), "", team_name(now[1].team))
    return table(head, rows, css="grid tape", left=())


def game_row(away: str, home: str, p_home: float, *, neutral: bool, playoffs: bool) -> str:
    away_pct, home_pct = percent_pair(p_home)
    notes = [t for t, show in (("Playoffs", playoffs), ("Neutral court", neutral)) if show]
    where = f'<div class="where">{", ".join(notes)}</div>' if notes else ""
    return (
        f'<div class="game"><div class="s{" lose" if p_home > 0.5 else ""}">'
        f'<span>{team_name(away)}</span><span class="p">{away_pct}%</span></div>'
        f"{rope(p_home, mini=True)}"
        f'<div class="s{" lose" if p_home < 0.5 else ""}"><span class="p">{home_pct}%</span>'
        f"<span>{team_name(home)}</span></div>{where}</div>"
    )


def elo_bar(rating: float, spread: float, mean: float = 1500) -> str:
    """Distance from league average; ``spread`` maps to half the cell."""
    w = 50 * (rating - mean) / spread
    style = f"left:{50 + min(w, 0):.1f}%;width:{abs(w):.1f}%"
    return f'<div class="elob"><i class="{"up" if w >= 0 else "down"}" style="{style}"></i><b></b></div>'  # noqa: E501


def stats(items: Iterable[tuple[str, str, str]]) -> str:
    """(label, value, explanation) figures."""
    cells = "".join(
        f'<div><div class="k">{k}</div><div class="n">{n}</div><div class="d">{d}</div></div>'
        for k, n, d in items
    )
    return f'<div class="stats">{cells}</div>'


def empty(title: str, text: str) -> str:
    return f'<div class="empty"><b>{escape(title)}</b><p>{escape(text)}</p></div>'


def section(title: str, lede: str = "") -> str:
    return f'<h2 class="sec">{title}</h2>' + (f'<div class="lede">{lede}</div>' if lede else "")


def legend(items: Iterable[tuple[str, str]]) -> str:
    keys = "".join(f'<span><i style="background:{c}"></i>{escape(t)}</span>' for t, c in items)
    return f'<div class="legend">{keys}</div>'
