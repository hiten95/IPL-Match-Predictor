"""Export the Flask predictor as static pages for hosting without a Python server."""
from itertools import permutations, product
from pathlib import Path
import re
from shutil import copytree

from app import create_app

OUTPUT = Path(__file__).resolve().parent / "dist/mobile"
LIVE = "https://ipl-match-predictor-hiten95.onrender.com"
REPORTS = {"evaluation": "model", "monitoring": "year"}
SNAPSHOTS = ("/metrics", "/api/season/2027")


def save_page(response, target):
    if response.status_code != 200:
        raise RuntimeError(f"Failed to render {target} ({response.status_code})")
    html = response.get_data(as_text=True)
    for path in SNAPSHOTS:
        html = html.replace(f'href="{path}"', f'href="{path}.json"')
    if (OUTPUT / "evaluation") in target.parents:
        html = html.replace("</main>", '<p><a href="/metrics.json">View model metrics as JSON</a></p></main>')
    for path in ("/docs", "/openapi.json"):
        html = html.replace(f'href="{path}', f'href="{LIVE}{path}')
    for section, parameter in REPORTS.items():
        html = html.replace(f'href="/{section}"', f'href="/{section}/"')
        html = re.sub(fr'href="\?{parameter}=([\w-]+)', fr'href="/{section}/\1/', html)
    html = html.replace("</head>", '<script defer src="/static/mobile.js"></script></head>')
    target.write_text(html, encoding="utf-8")


def main():
    app = create_app()
    app.testing = True
    app.config["SUBMISSIONS_PER_MINUTE"] = 2000
    client = app.test_client()
    clubs = app.jinja_env.globals["clubs"]
    folder = OUTPUT / "fixtures"
    folder.mkdir(parents=True, exist_ok=True)
    copytree("static", OUTPUT / "static", dirs_exist_ok=True)
    for path in SNAPSHOTS:
        response = client.get(path)
        if response.status_code != 200 or not isinstance(response.get_json(), dict):
            raise RuntimeError(f"Could not export {path}")
        target = OUTPUT / (path.lstrip("/") + ".json")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(response.data)
    save_page(client.get("/"), OUTPUT / "index.html")
    tracker = OUTPUT / "season/2027"
    tracker.mkdir(parents=True, exist_ok=True)
    save_page(client.get("/season/2027"), tracker / "index.html")
    for section, parameter in REPORTS.items():
        folder_root = OUTPUT / section
        folder_root.mkdir(exist_ok=True)
        response = client.get(f"/{section}")
        save_page(response, folder_root / "index.html")
        # Use the rendered links so newly published seasons are included.
        options = re.findall(fr'href="\?{parameter}=([\w-]+)', response.get_data(as_text=True))
        if not options:
            raise ValueError(f"No report options found for {section}")
        for option in options:
            destination = folder_root / option
            destination.mkdir(exist_ok=True)
            page = client.get(f"/{section}", query_string={parameter: option})
            save_page(page, destination / "index.html")
    for a, b in permutations(clubs, 2):
        for home, toss in product(("neutral", "a", "b"), ("unknown", "a_bat", "a_field", "b_bat", "b_field")):
            name = f"{clubs[a][1]}-{clubs[b][1]}-{home}-{toss}.html"
            response = client.post("/", data=dict(a=a, b=b, home=home, toss=toss))
            save_page(response, folder / name)


if __name__ == "__main__":
    main()
