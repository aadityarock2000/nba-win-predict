"""Colours, type and page styling."""

GROUND = "#0A1226"
PANEL = "#101A33"
RULE = "#263557"
INK = "#E8EDF7"
MUTED = "#A3B1CC"

# Warm is always the home side, cool is always the away side. The pair, and the four team
# colours, were checked for contrast on PANEL and for separation under colour-blindness.
HOME = "#D97F2E"
AWAY = "#3D8BD4"
SERIES = ["#1FA88C", "#B98A12", "#D65A9C", "#8A79E6"]

DISPLAY = "'Barlow Condensed', 'Roboto Condensed', 'Arial Narrow', sans-serif"
BODY = "Barlow, 'Helvetica Neue', Arial, sans-serif"
MONO = "'IBM Plex Mono', 'JetBrains Mono', Menlo, Consolas, monospace"

_CSS = """
@import url('https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@500;600;700&family=Barlow:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500;600&display=swap');
:root {
  --ground: GROUND_; --panel: PANEL_; --rule: RULE_; --ink: INK_; --muted: MUTED_;
  --home: HOME_; --away: AWAY_; --series: SERIES_;
  --display: DISPLAY_; --mono: MONO_;
}

/* Streamlit chrome */
[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"],
#MainMenu, footer { display: none !important; }
[data-testid="stMainBlockContainer"] { max-width: 1240px; padding: 1.5rem 2rem 4rem; }
[data-testid="stElementContainer"]:has(> .stMarkdown style) { display: none; }
[data-testid="stMarkdownContainer"] { margin-bottom: 0 !important; }
[data-testid="stMarkdownContainer"] p { margin: 0; }

/* Header */
.mast { display: flex; justify-content: space-between; align-items: flex-end; gap: 1rem 2rem;
  flex-wrap: wrap; border-bottom: 1px solid var(--rule); padding-bottom: .9rem; }
.mast .name { font: 700 2rem/1 var(--display); letter-spacing: .045em; text-transform: uppercase; }
.mast .sub { color: var(--muted); font-size: .95rem; margin-top: .35rem; }
.mast .facts { display: flex; gap: 1.75rem; }
.fact .k { color: var(--muted); font-size: .8rem; }
.fact .v { font: 500 .95rem/1.4 var(--mono); }
.notice { color: var(--muted); font-size: .92rem; line-height: 1.5; max-width: 110ch; }
.notice b { color: var(--ink); font-weight: 600; }

/* Tabs */
.stTabs [data-baseweb="tab-list"], .stTabs [role="tablist"] { gap: 1.75rem; }
.stTabs [role="tab"] p { font: 600 1.15rem/1.2 var(--display); letter-spacing: .03em; }

/* Panels */
.st-key-hero, .st-key-away_panel, .st-key-home_panel, .panel {
  background: var(--panel); border: 1px solid var(--rule); border-radius: 3px; }
.st-key-hero { padding: 1.1rem 1.5rem 1rem; }
.st-key-away_panel, .st-key-home_panel { padding: 1rem 1.25rem 1.1rem; }
.st-key-away_panel { border-top: 3px solid var(--away); }
.st-key-home_panel { border-top: 3px solid var(--home); }
.panel { padding: 1rem 1.25rem; }
h2.sec { font: 600 1.45rem/1.2 var(--display) !important; letter-spacing: .02em;
  padding: 0 !important; margin: .9rem 0 .25rem !important; }
.lede { color: var(--muted); font-size: .92rem; line-height: 1.5; max-width: 90ch; }
.side { display: flex; align-items: baseline; flex-wrap: wrap; gap: 0 .6rem; }
.side .t { font: 600 1.3rem/1.2 var(--display); letter-spacing: .02em; }
.side .r { color: var(--muted); font-size: .88rem; }

/* Tug of war */
.ends { display: flex; justify-content: space-between; gap: 1rem; }
.end:last-child { text-align: right; }
.end .who { font: 600 1.3rem/1.15 var(--display); letter-spacing: .02em; }
.end .role { font-size: .85rem; color: var(--muted); }
.end .role::before { content: ""; display: inline-block; width: .6rem; height: .6rem;
  margin-right: .4rem; border-radius: 1px; background: var(--c); }
.end .pct { font: 600 4rem/1 var(--mono); letter-spacing: -.05em; margin-top: .2rem; }
.end .pct small { font-size: .5em; font-weight: 500; letter-spacing: 0; margin-left: .06em; }
.end.trail .pct { color: var(--muted); }
.tug { position: relative; height: 62px; margin: .35rem 0 0; }
.tug > * { position: absolute; }
.rope { left: 0; right: 0; top: 26px; height: 10px; overflow: hidden; border-radius: 5px; }
/* Twice the track width and centred on the knot, so the twist slides with it. */
.rope i { position: absolute; top: 0; height: 100%; width: 200%;
  background: repeating-linear-gradient(115deg, #8794B0 0 7px, #5D6A88 7px 10px); }
.pull { top: 26px; height: 10px; }
.centre { left: 50%; top: 8px; height: 46px; width: 2px; margin-left: -1px;
  background: var(--ink); }
.ghost { top: 17px; height: 28px; width: 0; border-left: 2px dashed var(--ink);
  margin-left: -1px; opacity: .75; }
.knot { top: 14px; width: 22px; height: 34px; margin-left: -11px; border-radius: 7px;
  background: var(--c); box-shadow: 0 0 0 3px var(--panel);
  display: flex; justify-content: space-evenly; align-items: center; transform: skewX(-9deg); }
.knot::before, .knot::after { content: ""; width: 2px; height: 20px; border-radius: 1px;
  background: rgba(10, 18, 38, .55); }
.rope i, .pull, .knot { transition: left .55s cubic-bezier(.2, .8, .25, 1),
  width .55s cubic-bezier(.2, .8, .25, 1), background-color .25s linear; }
.scale { display: flex; justify-content: space-between; color: var(--muted);
  font: 400 .78rem/1 var(--mono); }
.scale span { width: 3.2rem; }
.scale span:nth-child(n+2):nth-child(-n+4) { text-align: center; }
.scale span:last-child { text-align: right; }
.verdict { display: flex; justify-content: space-between; flex-wrap: wrap; gap: .3rem 1.5rem;
  border-top: 1px solid var(--rule); margin-top: .85rem; padding-top: .75rem; font-size: .98rem; }
.verdict .delta { font-family: var(--mono); font-size: .92rem; }
.verdict .delta span { color: var(--muted); }
.stTabs [data-testid="stLayoutWrapper"]:has(> .st-key-hero) {
  position: sticky; top: 0; z-index: 20; background: var(--ground); }

/* Mini tug, used in the slate */
.mini { position: relative; height: 18px; }
.mini > * { position: absolute; }
.mini .rope { top: 7px; height: 4px; }
.mini .rope i { width: 100%; background: #5D6A88; }
.mini .pull { top: 7px; height: 4px; }
.mini .centre { top: 3px; height: 12px; width: 1px; }
.mini .knot { top: 2px; width: 10px; height: 14px; margin-left: -5px; border-radius: 3px;
  box-shadow: 0 0 0 2px var(--panel); }
.mini .knot::before, .mini .knot::after { display: none; }

/* Sliders: a flat track, because a filled one would read as a second probability bar */
[data-testid="stSlider"] [data-orientation] > div:first-child:not([data-rac]) {
  background: #34456E !important; }
[data-testid="stSlider"] div:has(> [data-testid="stSliderThumbValue"]) {
  width: 1rem; height: 1rem; background: var(--c) !important; }
.st-key-away_panel { --c: var(--away); }
.st-key-home_panel { --c: var(--home); }
[data-testid="stSliderThumbValue"], [data-testid="stSliderThumbValue"] * {
  font-family: var(--mono) !important; color: var(--ink) !important; }
[data-testid="stSliderTickBar"], [data-testid="stSliderTickBar"] * {
  font-family: var(--mono) !important; }

[data-testid="stMultiSelect"] [data-tag] { background: #2A3A60 !important;
  color: var(--ink) !important; }
[data-testid="stMultiSelect"] div:has(> [data-testid="stMultiSelectTagsContainer"]),
[data-testid="stMultiSelect"] [data-testid="stMultiSelectTagsContainer"] {
  height: auto !important; max-height: none !important; }
[data-testid="stMultiSelect"] [data-testid="stMultiSelectTagsContainer"],
[data-testid="stMultiSelect"] [aria-label="Selected values"] { flex-wrap: wrap !important; }

/* Tables */
.scroll { overflow-x: auto; }
table.grid { width: 100%; border-collapse: collapse; font-size: .93rem; margin: 0 !important; }
table.grid th, table.grid td { border: 0 !important;
  border-bottom: 1px solid var(--rule) !important; padding: .48rem .6rem !important;
  text-align: right; white-space: nowrap; }
table.grid tr { border-top: 0 !important; }
table.grid tbody tr:last-child td { border-bottom: 0 !important; }
table.grid th { color: var(--muted) !important; font-weight: 500; font-size: .84rem;
  vertical-align: bottom; }
table.grid td { font-family: var(--mono); font-variant-numeric: tabular-nums; }
table.grid .l { text-align: left; font-family: inherit; }
table.grid tr.on td { background: #1A2747; font-weight: 600; }
table.grid .dim { color: var(--muted); }
table.tape th:first-child, table.tape td:first-child { text-align: left; }
table.tape td:nth-child(2), table.tape th:nth-child(2) { text-align: center; white-space: normal;
  font-family: inherit; color: var(--muted); }
table.card td { white-space: normal; }
table.card .l { min-width: 8.5rem; }
table.ranks td { padding: .3rem .6rem !important; }
.edited { border-bottom: 2px solid var(--ink); }
.elob { position: relative; height: 10px; min-width: 90px; }
.elob i { position: absolute; top: 0; height: 10px; background: var(--series); }
.elob i.up { border-radius: 0 4px 4px 0; }
.elob i.down { border-radius: 4px 0 0 4px; background: #5D6A88; }
.elob b { position: absolute; left: 50%; top: -5px; height: 20px; width: 1px;
  background: var(--muted); }

[data-testid="stExpander"] summary p { font: 600 1.05rem/1.2 var(--display); }

/* Slate rows */
.day { font: 600 1.15rem/1.2 var(--display); letter-spacing: .02em; margin: 0 0 .5rem; }
.game { display: grid; grid-template-columns: 15rem 1fr 15rem; gap: .2rem 1rem;
  align-items: center; border-top: 1px solid var(--rule); padding: .55rem 0; }
.game .s { display: flex; justify-content: space-between; gap: .6rem; align-items: baseline; }
.game .p { font: 500 1rem/1 var(--mono); }
.game .s.lose { color: var(--muted); }
.game .where { grid-column: 1 / -1; color: var(--muted); font-size: .84rem; }
.short { display: none; }

/* Figures and facts */
.stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(9.5rem, 1fr));
  gap: 1rem 2rem; }
.stats .n { font: 600 1.9rem/1.15 var(--mono); letter-spacing: -.03em; }
.stats .k { font-size: .92rem; }
.stats .d { color: var(--muted); font-size: .84rem; line-height: 1.4; }
.empty { border-left: 3px solid var(--rule); padding: .25rem 0 .25rem 1rem; max-width: 70ch; }
.empty b { font-weight: 600; }
.empty p { color: var(--muted); font-size: .93rem; line-height: 1.5; }
.legend { display: flex; flex-wrap: wrap; gap: .3rem 1.2rem; font-size: .9rem; }
.legend i { display: inline-block; width: 1rem; height: 3px; margin-right: .45rem;
  vertical-align: middle; border-radius: 2px; }

:focus-visible { outline: 2px solid var(--ink) !important; outline-offset: 2px; }

@media (max-width: 640px) {
  [data-testid="stMainBlockContainer"] { padding: 1rem .9rem 3rem; }
  .mast .name { font-size: 1.6rem; }
  .stTabs [data-baseweb="tab-list"], .stTabs [role="tablist"] { gap: .95rem; }
  .st-key-hero { padding: .75rem .9rem .7rem; }
  .end .pct { font-size: 2.5rem; }
  .end .who { font-size: 1.1rem; }
  .tug { height: 54px; }
  .verdict { margin-top: .6rem; padding-top: .55rem; font-size: .9rem; }
  .verdict .delta { font-size: .82rem; }
  .panel { padding: .85rem .9rem; }
  .game { grid-template-columns: 5.8rem 1fr 5.8rem; gap: .2rem .6rem; }
  table.grid th, table.grid td { padding-left: .4rem !important; padding-right: .4rem !important; }
  table.models .l { position: sticky; left: 0; background: var(--panel); white-space: normal; }
  table.models tr.on .l { background: #1A2747; }
  .st-key-options { flex-direction: row !important; }
  .long { display: none; }
  .short { display: inline; }
}
@media (prefers-reduced-motion: reduce) {
  .rope i, .pull, .knot { transition: none; }
}
"""


def stylesheet() -> str:
    css = _CSS
    for name in ("GROUND", "PANEL", "RULE", "INK", "MUTED", "HOME", "AWAY", "DISPLAY", "MONO"):
        css = css.replace(f"{name}_", globals()[name])
    # Markdown would end the style block at a blank line.
    css = css.replace("SERIES_", SERIES[0]).replace("\n\n", "\n")
    return f"<style>{css}</style>"
