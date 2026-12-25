"""Plotly figures."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

import theme

CONFIG = {"displayModeBar": False, "scrollZoom": False, "doubleClick": False}
REFERENCE = {"color": theme.MUTED, "width": 1.5, "dash": "6px,4px"}


def _style(fig: go.Figure, height: int, **margin: int) -> go.Figure:
    fig.update_layout(
        height=height,
        margin={"l": 12, "r": 12, "t": 14, "b": 12} | margin,
        paper_bgcolor=theme.PANEL,
        plot_bgcolor=theme.PANEL,
        font={"family": theme.BODY, "size": 13, "color": theme.MUTED},
        hoverlabel={
            "bgcolor": theme.GROUND,
            "bordercolor": theme.RULE,
            "font": {"family": theme.MONO, "size": 13, "color": theme.INK},
        },
        showlegend=False,
        dragmode=False,
    )
    axis = {
        "gridcolor": theme.RULE,
        "linecolor": theme.RULE,
        "zerolinecolor": theme.RULE,
        "tickfont": {"family": theme.MONO, "size": 12},
        "automargin": True,
        "fixedrange": True,
    }
    fig.update_xaxes(**axis)
    fig.update_yaxes(**axis)
    return fig


def _directions(fig: go.Figure, left: str, right: str) -> None:
    """Say what each side of zero means, above the plot."""
    for text, x, anchor in ((left, 0, "left"), (right, 1, "right")):
        fig.add_annotation(
            text=text, x=x, xref="paper", xanchor=anchor, y=1, yref="paper", yanchor="bottom",
            yshift=10, showarrow=False,
        )  # fmt: skip


def drivers(values: dict[str, float], away: str, home: str) -> go.Figure:
    """Diverging bars: left pulls toward the away side, right toward home."""
    x = np.array(list(values.values()))
    shown = [f"{abs(v):.2f}" if abs(v) >= 0.005 else "0" for v in x]
    hover = [
        f"{name}<br>" + (f"{s} toward {home if v > 0 else away}" if s != "0" else "No pull")
        for name, s, v in zip(values, shown, x, strict=True)
    ]
    fig = go.Figure(
        go.Bar(
            x=x,
            y=list(range(len(x))),
            orientation="h",
            width=0.3,
            marker={"color": np.where(x > 0, theme.HOME, theme.AWAY), "cornerradius": 4},
            text=shown,
            textposition="outside",
            textangle=0,
            textfont={"family": theme.MONO, "size": 13, "color": theme.INK},
            cliponaxis=False,
            customdata=hover,
            hovertemplate="%{customdata}<extra></extra>",
        )
    )
    for i, name in enumerate(values):
        fig.add_annotation(
            text=name, x=0, xref="paper", xanchor="left", y=i - 0.38, showarrow=False,
            font={"size": 14, "color": theme.INK},
        )  # fmt: skip
    # The floor keeps near-zero pulls looking small instead of filling the panel.
    limit = max(0.5, float(np.abs(x).max())) * 1.22
    _style(fig, 62 * len(values) + 50, t=38)
    fig.update_xaxes(range=[-limit, limit], visible=False)
    fig.update_yaxes(range=[len(values) - 0.6, -0.68], visible=False)
    fig.add_vline(x=0, line={"color": theme.MUTED, "width": 1})
    _directions(fig, f"Toward {away} (away)", f"Toward {home} (home)")
    return fig


def elo_trend(trace: pd.DataFrame, colours: dict[str, str]) -> go.Figure:
    """One line per team; ``trace`` has date, team, rating."""
    fig = go.Figure()
    for team, colour in colours.items():
        t = trace[trace["team"] == team]
        fig.add_scatter(
            x=t["date"], y=t["rating"], name=team, mode="lines",
            line={"color": colour, "width": 2},
            hovertemplate=f"{team} %{{y:.0f}}<extra></extra>",
        )  # fmt: skip
        fig.add_scatter(
            x=t["date"].tail(1), y=t["rating"].tail(1), mode="markers", hoverinfo="skip",
            marker={"color": colour, "size": 10, "line": {"color": theme.PANEL, "width": 2}},
        )  # fmt: skip
    _style(fig, 380)
    fig.update_layout(hovermode="x unified")
    fig.update_xaxes(showgrid=False, tickformat="%b", dtick="M1", hoverformat="%b %-d, %Y")
    fig.update_yaxes(tickformat="d", nticks=7)
    fig.add_hline(
        y=1500, line=REFERENCE, layer="below", annotation_text="League average 1500",
        annotation_position="bottom right", annotation_font_size=12,
    )  # fmt: skip
    return fig


def reliability(bins: pd.DataFrame) -> go.Figure:
    """Predicted against observed win rate, with a 95% Wilson interval for each bin."""
    p, n, z = bins["observed"], bins["games"], 1.96
    mid = (p + z**2 / (2 * n)) / (1 + z**2 / n)
    half = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / (1 + z**2 / n)
    fig = go.Figure()
    fig.add_scatter(x=[0, 1], y=[0, 1], mode="lines", hoverinfo="skip", line=REFERENCE)
    fig.add_scatter(
        x=bins["predicted"], y=p, mode="markers",
        marker={"color": theme.SERIES[0], "size": 11, "line": {"color": theme.PANEL, "width": 2}},
        error_y={"type": "data", "symmetric": False, "array": mid + half - p,
                 "arrayminus": p - (mid - half), "color": theme.SERIES[0], "thickness": 1.5,
                 "width": 0},
        customdata=n,
        hovertemplate="Predicted %{x:.1%}<br>Happened %{y:.1%}<br>%{customdata} games"
        "<extra></extra>",
    )  # fmt: skip
    fig.add_annotation(
        text="Perfect calibration", x=0.12, y=0.12, ax=0.26, ay=0.06, axref="x", ayref="y",
        xanchor="left", arrowcolor=theme.MUTED, arrowwidth=1, arrowhead=0, standoff=3,
    )  # fmt: skip
    _style(fig, 400, r=26, b=60)
    ticks = {"tickformat": ".0%", "range": [0, 1], "tickvals": [0, 0.25, 0.5, 0.75, 1]}
    fig.update_xaxes(title="Predicted home win chance", title_font_size=13, **ticks)
    fig.update_yaxes(title="How often home won", title_font_size=13, **ticks)
    return fig


def confidence(buckets: pd.DataFrame) -> go.Figure:
    """Accuracy per confidence bucket, with what the model expected of itself."""
    ticks = [f"{b}<br>{n} games" for b, n in zip(buckets.index, buckets["games"], strict=True)]
    fig = go.Figure(
        go.Bar(
            x=ticks, y=buckets["accuracy"], width=0.4,
            marker={"color": theme.SERIES[0], "cornerradius": 4},
            customdata=buckets["expected"],
            hovertemplate="Picked right %{y:.1%}<br>Expected %{customdata:.1%}<extra></extra>",
        )
    )  # fmt: skip
    # A text trace, because Plotly shrinks labels that belong to narrow bars.
    fig.add_scatter(
        x=ticks, y=[0.045] * len(ticks), mode="text", hoverinfo="skip",
        text=[f"{v:.0%}" for v in buckets["accuracy"]],
        textfont={"family": theme.MONO, "size": 13, "color": theme.GROUND},
    )  # fmt: skip
    fig.add_scatter(
        x=ticks, y=buckets["expected"], mode="markers", hoverinfo="skip",
        marker={"symbol": "line-ew", "size": 24, "line": {"color": theme.INK, "width": 2}},
    )  # fmt: skip
    _style(fig, 400)
    fig.update_xaxes(showgrid=False, tickfont={"family": theme.BODY, "size": 12})
    fig.update_yaxes(
        title="Winners picked",
        title_font_size=13,
        range=[0, 1],
        tickformat=".0%",
        tickvals=[0, 0.25, 0.5, 0.75, 1],
    )
    return fig


def versus(diffs: dict[str, dict[str, float]], labels: dict[str, str]) -> go.Figure:
    """Log-loss difference against each alternative, with its 95% interval."""
    d = pd.DataFrame(diffs).T
    fig = go.Figure(
        go.Scatter(
            x=d["mean"], y=[labels[k] for k in d.index], mode="markers",
            marker={"color": theme.SERIES[0], "size": 10},
            error_x={"type": "data", "symmetric": False, "array": d["high"] - d["mean"],
                     "arrayminus": d["mean"] - d["low"], "color": theme.SERIES[0],
                     "thickness": 2, "width": 0},
            customdata=d[["low", "high"]],
            hovertemplate="%{x:+.4f}<br>95% interval %{customdata[0]:+.4f} to "
            "%{customdata[1]:+.4f}<extra></extra>",
        )
    )  # fmt: skip
    limit = float(d[["low", "high"]].abs().to_numpy().max()) * 1.12
    _style(fig, 70 * len(d) + 80, t=38)
    fig.update_xaxes(range=[-limit, limit], tickformat=".3f", nticks=4, zeroline=False)
    fig.update_yaxes(
        autorange="reversed",
        showgrid=False,
        tickfont={"family": theme.BODY, "size": 14, "color": theme.INK},
    )
    fig.add_vline(x=0, line={"color": theme.INK, "width": 1})
    _directions(fig, "This model better", "Other better")
    return fig
