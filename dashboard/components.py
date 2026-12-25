"""HTML fragments. Everything is emitted on one line so markdown leaves it alone."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import date
from html import escape

from nbawin.teams import TEAMS


def day(d: date) -> str:
    return f"{d:%b} {d.day}, {d.year}"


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


def hero(away: str, home: str, p_home: float, p_before: float, *, edited: bool) -> str:
    away_pct, home_pct = percent_pair(p_home)

    def end(team: str, role: str, pct: str, trailing: bool) -> str:
        return (
            f'<div class="end{" trail" if trailing else ""}">'
            f'<div class="role" style="--c:var(--{role.lower()})">{TEAMS[team]}</div>'
            f'<div class="pct">{pct}<small>%</small></div></div>'
        )

    lead, p = (home, p_home) if p_home >= 0.5 else (away, 1 - p_home)
    name, times = TEAMS[lead], round(100 * p)
    if p < 0.525:
        call = "Too close to call"
    elif p < 0.6:
        call = f"{name}, but only just"
    elif p < 0.75:
        call = f"{name} should win"
    else:
        call = f"{name} are strong favorites"
    says = f"If they played this game 100 times, we would expect {name} to win about {times}."
    if edited:
        moved = round(100 * p_home, 1) - round(100 * p_before, 1)
        gainer = home if moved >= 0 else away
        says += f" <b>Your changes: {abs(moved):.1f} points toward {TEAMS[gainer]}.</b>"
    return (
        f'<div class="call">{call}</div><div class="ends">'
        + end(away, "Away", away_pct, p_home > 0.5)
        + end(home, "Home", home_pct, p_home < 0.5)
        + "</div>"
        + rope(p_home, baseline=p_before if edited else None)
        + f'<div class="verdict">{says}</div>'
    )


def _form(margin: float) -> str:
    if abs(margin) < 0.05:
        return "have broken even"
    verb = "have outscored opponents" if margin > 0 else "have been outscored"
    return f"{verb} by {abs(margin):.1f} points a game"


def _days(n: int) -> str:
    return "4 or more days" if n >= 4 else "no days" if n == 0 else f"{n} day{'s' * (n > 1)}"


def _names(absences) -> str:
    listed = [
        escape(a.name) + (" (questionable)" if a.status == "Day-To-Day" else "") for a in absences
    ]
    return " and ".join(filter(None, [", ".join(listed[:-1]), listed[-1]]))


def missing(prediction, *, reported: bool) -> str:
    """Who is hurt on each side, and what the trial model makes of it."""
    if not reported:
        return ""
    sides = (
        (TEAMS[prediction.away], prediction.away_absences),
        (TEAMS[prediction.home], prediction.home_absences),
    )
    rows = "".join(
        f"<p><b>{team}</b> {_names(out) if out else 'No regulars listed as hurt'}</p>"
        for team, out in sides
    )
    note = ""
    if prediction.trial_home_win_prob is not None:
        p = prediction.trial_home_win_prob
        side = prediction.home if p >= 0.5 else prediction.away
        note = (
            "<p>The odds above do not count injuries. A test version that does gives "
            f"{TEAMS[side]} {max(p, 1 - p):.1%}. It takes over only if its live record is "
            "better.</p>"
        )
    return f'<div class="hurt"><div class="side">Out or doubtful</div>{rows}{note}</div>'


def reasons(prediction, *, neutral: bool) -> str:
    """Each driver as a sentence, with how hard it pushes and toward whom."""
    a, h = prediction.away_profile, prediction.home_profile
    away, home = TEAMS[a.team], TEAMS[h.team]
    if a.games_played and h.games_played:
        recent = f"Over their last 10 games, {away} {_form(a.form_margin)}. "
        recent += f"{home} {_form(h.form_margin)}."
        season = f"This season, {away} {_form(a.season_margin)}. "
        season += f"{home} {_form(h.season_margin)}. Home and road records count too."
    else:
        recent = season = "Not enough games yet this season."
    text = {
        "Team strength (Elo)": (
            "Team strength",
            f"{away} are rated {a.elo:.0f} and {home} {h.elo:.0f}. An average team is 1500.",
        ),
        "Recent form": ("Recent form", recent),
        "Season margin": ("The season so far", season),
        "Rest & schedule": (
            "Rest",
            f"{away} have had {_days(a.rest_days)} off and {home} {_days(h.rest_days)}. A busy "
            "week counts against a team.",
        ),
        "Home court & stage": (
            "Home court",
            "Neutral court, so nobody gets the home boost." if neutral
            else f"{home} are at home, and home teams win more often.",
        ),
    }  # fmt: skip
    drivers = sorted(prediction.drivers.items(), key=lambda kv: -abs(kv[1]))
    longest = max(0.4, *(abs(v) for _, v in drivers))
    rows = ""
    for name, pull in drivers:
        size = abs(pull)
        title, sentence = text[name]
        if size < 0.03:
            push, side = "Hardly matters", "none"
        else:
            word = "Slight edge" if size < 0.15 else "Clear edge" if size < 0.4 else "Big edge"
            push, side = f"{word}: {home if pull > 0 else away}", "home" if pull > 0 else "away"
        rows += (
            f'<li class="{side}"><div class="t"><b>{title}</b><span>{push}</span></div>'
            f'<div class="m"><i style="width:{max(2, 100 * size / longest):.0f}%"></i></div>'
            f"<p>{sentence}</p></li>"
        )
    return f'<ul class="why">{rows}</ul>'


def bars(rows: Iterable[tuple[str, float, bool]]) -> str:
    """Labelled shares of 100%; the flagged row is highlighted."""
    return '<div class="bars">' + "".join(
        f'<div class="{"on" if on else ""}"><span>{label}</span><b>{value:.1%}</b>'
        f'<div class="m"><i style="width:{100 * value:.1f}%"></i></div></div>'
        for label, value, on in rows
    ) + "</div>"  # fmt: skip


def glossary(items: Iterable[tuple[str, str]]) -> str:
    return '<dl class="gloss">' + "".join(
        f"<div><dt>{term}</dt><dd>{text}</dd></div>" for term, text in items
    ) + "</dl>"  # fmt: skip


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
