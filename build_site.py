"""Build a read-only copy of the web page for GitHub Pages (docs/). Run again after new research."""
import json, shutil
import agent, app

D = agent.ROOT / "docs"
shutil.rmtree(D, ignore_errors=True)
(D / "reports").mkdir(parents=True)
slugs = sorted(p.stem for p in agent.OUT.glob("*.json"))
for s in slugs:
    shutil.copy(agent.OUT / f"{s}.json", D / "reports")
(D / "reports.json").write_text(json.dumps(slugs))
(D / "feed.json").write_text(json.dumps(app.feed()))
(D / "feed.csv").write_bytes(app.to_csv(app.feed()))
page = (agent.ROOT / "static/index.html").read_text()
for old, new in [("fetch('/api/reports/'+slug)", "fetch('reports/'+slug+'.json')"),
                 ("fetch('/api/reports')", "fetch('reports.json')"), ("fetch('/api/feed')", "fetch('feed.json')"),
                 ('href="/feed.csv"', 'href="feed.csv"'), ('<form id="f">', '<form id="f" hidden>'),
                 ('flowcode.mihiragarwal.com/" hidden>', 'flowcode.mihiragarwal.com/">'),
                 ("Enter a company to see where Flowcode could help, with sources.",
                  "Where Flowcode could help, with sources. Saved results from real runs. Log in to research a new company.")]:
    if old not in page:
        raise SystemExit(f"index.html changed, cannot find: {old}")
    page = page.replace(old, new)
(D / "index.html").write_text(page)
(D / ".nojekyll").touch()
