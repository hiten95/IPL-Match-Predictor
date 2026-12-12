"""Export the Flask predictor as static pages for hosting without a Python server."""
from itertools import permutations, product
from pathlib import Path
from shutil import copytree

from app import create_app

OUTPUT = Path(__file__).resolve().parent / "dist/mobile"
LIVE = "https://ipl-match-predictor-hiten95.onrender.com"


def save_page(response, target):
    if response.status_code != 200:
        raise RuntimeError(f"Failed to render {target} ({response.status_code})")
    html = response.get_data(as_text=True)
    for path in ("/docs", "/openapi.json", "/api/", "/metrics", "/evaluation", "/monitoring"):
        html = html.replace(f'href="{path}', f'href="{LIVE}{path}')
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
    save_page(client.get("/"), OUTPUT / "index.html")
    tracker = OUTPUT / "season/2027"
    tracker.mkdir(parents=True, exist_ok=True)
    save_page(client.get("/season/2027"), tracker / "index.html")
    for a, b in permutations(clubs, 2):
        for home, toss in product(("neutral", "a", "b"), ("unknown", "a_bat", "a_field", "b_bat", "b_field")):
            name = f"{clubs[a][1]}-{clubs[b][1]}-{home}-{toss}.html"
            response = client.post("/", data=dict(a=a, b=b, home=home, toss=toss))
            save_page(response, folder / name)


if __name__ == "__main__":
    main()
