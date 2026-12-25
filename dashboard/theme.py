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
.mast { padding-bottom: .4rem; }
.mast h1 { font: 700 2rem/1.05 var(--display) !important; letter-spacing: .02em;
  padding: 0 !important; margin: 0 !important; }
.mast .sub { color: var(--muted); font-size: 1.05rem; margin-top: .3rem; }
.notice { color: var(--muted); font-size: .92rem; line-height: 1.5; max-width: 110ch; }
.notice b { color: var(--ink); font-weight: 600; }

/* Tabs */
.stTabs [data-baseweb="tab-list"], .stTabs [role="tablist"] { gap: 1.75rem; }
.stTabs [role="tab"] p { font: 600 1.15rem/1.2 var(--display); letter-spacing: .03em; }

/* Panels */
.st-key-hero, .st-key-about_top, .st-key-about_more, .panel {
  background: var(--panel); border: 1px solid var(--rule); border-radius: 3px; }
.st-key-hero { padding: 1.1rem 1.5rem 1rem; }
.panel { padding: 1rem 1.25rem; }
h2.sec { font: 600 1.45rem/1.2 var(--display) !important; letter-spacing: .02em;
  padding: 0 !important; margin: .9rem 0 .25rem !important; }
.lede { color: var(--muted); font-size: .92rem; line-height: 1.5; max-width: 90ch; }
.side { font: 600 1.15rem/1.3 var(--display); letter-spacing: .02em; color: var(--c); }

/* Predict page: summary, matchup, then the rest of the story. On a phone the matchup comes
   second, so nobody has to scroll past the explanation to play. */
.st-key-page { display: grid !important; gap: 1.25rem 2rem !important;
  grid-template-columns: minmax(0, 21rem) minmax(0, 1fr); grid-template-rows: auto 1fr;
  align-items: start; padding-top: .6rem; }
.st-key-page > * { min-width: 0; width: 100% !important; }
.st-key-page > :nth-child(1) { grid-area: 1 / 1; }
.st-key-page > :nth-child(2) { grid-area: 1 / 2 / 3 / 3; }
.st-key-page > :nth-child(3) { grid-area: 2 / 1; }
.st-key-about_top, .st-key-about_more { padding: 1.2rem 1.3rem 1.3rem; }
.kpi { font: 700 4.6rem/.9 var(--display); }
.kpi-t { font: 600 1.35rem/1.2 var(--display); margin: .35rem 0 .6rem; }
.say { color: var(--muted); font-size: .97rem; line-height: 1.55; margin: 0 0 .7rem !important; }
.say b { color: var(--ink); font-weight: 600; }
.say a { color: var(--ink) !important; text-decoration: underline; }
.st-key-about_more h3 { font: 600 1.25rem/1.2 var(--display) !important; padding: 0 !important;
  margin: 1.1rem 0 .5rem !important; }
.st-key-about_more h3:first-child { margin-top: 0 !important; }
.m { height: 8px; border-radius: 4px; background: #22304F; overflow: hidden; }
.m i { display: block; height: 100%; border-radius: 4px; background: #7685A6; }
.bars > div { display: grid; grid-template-columns: 1fr auto; gap: .25rem .6rem;
  margin-top: .75rem; font-size: .95rem; color: var(--muted); }
.bars b { font-weight: 600; }
.bars .m { grid-column: 1 / -1; }
.bars .on { color: var(--ink); }
.bars .on i { background: var(--series); }
ol.pipe { list-style: none; margin: 0 !important; padding: 0 !important; }
ol.pipe li { display: grid; grid-template-columns: 3rem 1fr; gap: .9rem; margin: 0 !important;
  padding: 0 0 1rem !important; position: relative; }
ol.pipe li:not(:last-child)::after { content: ""; position: absolute; left: 1.5rem; bottom: .15rem;
  height: .75rem; border-left: 2px solid var(--rule); }
ol.pipe svg { width: 3rem; height: 2.75rem; }
ol.pipe b { display: block; font-weight: 600; }
ol.pipe span { color: var(--muted); font-size: .93rem; line-height: 1.45; display: block; }

/* Picking a game */
.ask { font-weight: 600; margin-top: .5rem; }
.st-key-play h2.sec { margin-top: 0 !important; font-size: 2rem !important; }
.st-key-play .lede { font-size: 1rem; }
.st-key-games { display: grid !important; gap: .6rem !important;
  grid-template-columns: repeat(4, minmax(0, 1fr)); }
.st-key-games > *, .st-key-cards > *, .st-key-tiles > * { width: 100% !important; min-width: 0; }
.st-key-games button, .st-key-cards button, .st-key-tiles button {
  background-color: var(--panel); border: 1px solid #3A4B75; border-radius: 6px;
  color: var(--ink); transition: border-color .15s, background-color .15s; }
.st-key-games button:hover, .st-key-cards button:hover, .st-key-tiles button:hover {
  border-color: var(--ink); background-color: #18244A; color: var(--ink); }
.st-key-games button { padding: .6rem .5rem; }
.st-key-games button p { font-size: .9rem; line-height: 1.45; color: var(--muted); }
.st-key-games button strong { font: 600 1.15rem/1.2 var(--display); color: var(--ink); }
.st-key-games button[kind="primary"], .st-key-games [data-testid="stBaseButton-primary"] {
  border: 2px solid var(--ink); background-color: #1C2A4D; }
.st-key-cards { display: grid !important; gap: .9rem !important; align-items: center !important;
  grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); }
.at { color: var(--muted); font: 600 1.2rem/1 var(--display); }
.st-key-cards button { min-height: 9rem; padding: 1rem 1rem 1rem 8rem; justify-content: flex-start;
  text-align: left; background-repeat: no-repeat; background-position: 1.1rem center;
  background-size: auto 6.6rem; }
.st-key-cards button p { font-size: .92rem; line-height: 1.5; color: var(--muted);
  text-align: left; }
.st-key-cards button strong { font: 600 1.55rem/1.15 var(--display); color: var(--ink); }
.st-key-filters { display: flex !important; flex-direction: row !important; flex-wrap: wrap;
  gap: .8rem 2.5rem !important; }
.st-key-filters > * { width: auto !important; }
.st-key-tiles { display: grid !important; gap: .6rem !important;
  grid-template-columns: repeat(auto-fill, minmax(12.5rem, 1fr)); }
.st-key-tiles button { min-height: 3.6rem; padding-left: 3.4rem; justify-content: flex-start;
  text-align: left; background-repeat: no-repeat; background-position: .7rem center;
  background-size: auto 2.4rem; }
.st-key-tiles button p { text-align: left; }
.st-key-cards button > *, .st-key-tiles button > * { flex: 1; justify-content: flex-start; }
.st-key-cards button [data-testid="stMarkdownContainer"],
.st-key-tiles button [data-testid="stMarkdownContainer"] { width: 100%; }

/* Reasons, glossary, timeline */
ul.why { list-style: none; margin: .4rem 0 0 !important; padding: 0 !important; }
ul.why li { margin: 0 !important; padding: .85rem 0 !important; border-top: 1px solid var(--rule); }
ul.why .t { display: flex; justify-content: space-between; flex-wrap: wrap; gap: 0 1rem;
  margin-bottom: .45rem; }
ul.why b { font-weight: 600; font-size: 1.05rem; }
ul.why p { color: var(--muted); font-size: .95rem; line-height: 1.5; margin-top: .45rem; }
ul.why .home i { background: var(--home); }
ul.why .away i { background: var(--away); }
ul.why .none .t span { color: var(--muted); }
dl.gloss { display: grid; grid-template-columns: repeat(auto-fit, minmax(11.5rem, 1fr));
  gap: .9rem 2rem; margin: .4rem 0 0; }
dl.gloss dt { font-weight: 600; }
dl.gloss dd { margin: .1rem 0 0; color: var(--muted); font-size: .93rem; line-height: 1.5; }
.years { display: grid; grid-template-columns: repeat(12, minmax(0, 1fr)); gap: 4px;
  margin-top: .5rem; }
.years div { padding: .7rem .5rem; border-radius: 4px; background: #22304F; }
.years b { display: block; font: 600 1.02rem/1.2 var(--display); }
.years span { font-size: .8rem; line-height: 1.25; display: block; margin-top: .15rem; }
.years .warm { background: transparent; box-shadow: inset 0 0 0 1px var(--rule);
  color: var(--muted); }
.years .pick { background: #2F4A86; }
.years .exam { background: var(--series); color: var(--ground); }
.years .live { background: transparent; box-shadow: inset 0 0 0 2px var(--series); }

/* Tug of war */
.ends { display: flex; justify-content: space-between; gap: 1rem; }
.end:last-child { text-align: right; }
.call { font: 600 1.7rem/1.15 var(--display); margin-bottom: .7rem; }
.end .role { font-size: 1rem; }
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
.verdict { font-size: 1rem; line-height: 1.5; color: var(--muted); }
.verdict b { color: var(--ink); font-weight: 600; }
.hurt { margin: .4rem 0 1rem; padding: .85rem 1.1rem; border: 1px solid var(--rule);
  border-radius: 3px; }
.hurt p { margin: .3rem 0 0 !important; line-height: 1.5; color: var(--muted); }
.hurt p b { color: var(--ink); font-weight: 600; }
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
table.card td { white-space: normal; }
table.card .l { min-width: 8.5rem; }
table.ranks td { padding: .3rem .6rem !important; }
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

@media (max-width: 960px) {
  .st-key-page { grid-template-columns: minmax(0, 1fr); grid-template-rows: none; }
  .st-key-page > :nth-child(n) { grid-area: auto; }
}
@media (max-width: 640px) {
  [data-testid="stMainBlockContainer"] { padding: 1rem .9rem 3rem; }
  .mast h1 { font-size: 1.7rem !important; }
  .stTabs [data-baseweb="tab-list"], .stTabs [role="tablist"] { gap: .95rem; }
  .st-key-hero { padding: .75rem .9rem .7rem; }
  .end .pct { font-size: 2.5rem; }
  .end .role { font-size: .92rem; }
  .call { font-size: 1.4rem; margin-bottom: .5rem; }
  .tug { height: 54px; }
  .panel { padding: .85rem .9rem; }
  .game { grid-template-columns: 5.8rem 1fr 5.8rem; gap: .2rem .6rem; }
  table.grid th, table.grid td { padding-left: .4rem !important; padding-right: .4rem !important; }
  table.models .l { position: sticky; left: 0; background: var(--panel); white-space: normal; }
  table.models tr.on .l { background: #1A2747; }
  .st-key-games { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .st-key-cards { gap: .5rem !important; }
  .st-key-cards button { padding: 6.2rem .5rem .8rem; justify-content: center; min-height: 13rem;
    background-position: center .9rem; background-size: auto 5rem; }
  .st-key-cards button p { text-align: center; }
  .st-key-cards button strong { font-size: 1.25rem; }
  .st-key-tiles { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .years { grid-template-columns: repeat(4, minmax(0, 1fr)); }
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
