"""Bundle the Streamlit dashboard as a static site that runs in the visitor's browser.

stlite runs Streamlit on Pyodide (CPython compiled to WebAssembly), so GitHub Pages can host the
real app, model included, with no server to pay for or wake up.
"""

from __future__ import annotations

import json
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BOX_SEASONS = 3  # keep in step with nbawin.predictor.BOX_SEASONS
SITE = ROOT / "_site"
STLITE = "https://cdn.jsdelivr.net/npm/@stlite/browser@1.16.0/build"
PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.0/full/pyodide.mjs"
BUNDLE = ["src/nbawin/**/*.py", "dashboard/**/*.py", "data/**/*.csv", "models/**/*", "reports/*"]

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>NBA win probability</title>
<meta name="description" content="Pick a matchup, drag the sliders, see the win probability move.">
<link rel="stylesheet" href="{stlite}/stlite.css">
<style>
  body {{ margin: 0; background: #0a1226; color: #e6ecf8; font-family: ui-monospace, monospace; }}
  #boot {{ position: fixed; inset: 0; z-index: 10; background: #0a1226;
    display: grid; place-content: center; padding: 24px; }}
  #boot p {{ max-width: 34ch; line-height: 1.6; margin: 0 0 8px; }}
  #boot .sub {{ color: #93a3c4; }}
</style>
</head>
<body>
<div id="root"></div>
<div id="boot" role="status">
  <p>Loading the model into your browser.</p>
  <p class="sub">The first visit downloads a Python runtime and can take up to a minute.
  Later visits are faster.</p>
</div>
<script type="module">
  import {{ mount }} from "{stlite}/stlite.js";
  mount({options}, document.getElementById("root"));
  const boot = document.getElementById("boot");
  new MutationObserver((_, watcher) => {{
    if (document.querySelector('[data-testid="stMarkdownContainer"]')) {{
      boot.remove();
      watcher.disconnect();
    }}
  }}).observe(document.body, {{ childList: true, subtree: true }});
</script>
<noscript>This dashboard needs JavaScript.</noscript>
</body>
</html>
"""


def flatten(config: dict, prefix: str = "") -> dict:
    """{'theme': {'base': 'dark'}} -> {'theme.base': 'dark'}, the form stlite expects."""
    out = {}
    for key, value in config.items():
        if isinstance(value, dict):
            out |= flatten(value, f"{prefix}{key}.")
        else:
            out[prefix + key] = value
    return out


def main() -> None:
    SITE.mkdir(exist_ok=True)
    # The predictor reads only the latest box scores; shipping all of them doubles the download.
    skip = {p.name for p in sorted((ROOT / "data" / "raw").glob("players_*.csv"))[:-BOX_SEASONS]}
    with zipfile.ZipFile(SITE / "app.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for pattern in BUNDLE:
            for path in sorted(ROOT.glob(pattern)):
                if path.is_file() and path.name not in skip:
                    z.write(path, path.relative_to(ROOT))
    config = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text())
    options = {
        "entrypoint": "dashboard/app.py",
        "archives": [{"url": "./app.zip", "format": "zip"}],
        "prebuiltPackageNames": ["lightgbm"],
        "requirements": ["plotly"],
        "pyodideUrl": PYODIDE,
        "streamlitConfig": flatten({k: v for k, v in config.items() if k in {"theme", "client"}}),
    }
    page = PAGE.format(stlite=STLITE, options=json.dumps(options, indent=2))
    (SITE / "index.html").write_text(page)
    (SITE / ".nojekyll").touch()
    print(f"{SITE}: app.zip {(SITE / 'app.zip').stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
