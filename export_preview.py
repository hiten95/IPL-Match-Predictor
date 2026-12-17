"""Build a self-contained, interactive snapshot using the actual Flask views."""
import base64
import itertools
import json
import mimetypes
import re
from pathlib import Path

from app import create_app

ROOT = Path(__file__).resolve().parent


def asset(name):
    data = (ROOT / "static" / name).read_bytes()
    return f"data:{mimetypes.guess_type(name)[0]};base64,{base64.b64encode(data).decode()}"


def between(text, start, end):
    return text.split(start, 1)[1].split(end, 1)[0]


def build():
    app = create_app()
    app.testing = True
    app.config["SUBMISSIONS_PER_MINUTE"] = 2000
    client = app.test_client()
    clubs = app.jinja_env.globals["clubs"]
    page = client.get("/").get_data(as_text=True)
    season = client.get("/season/2027").get_data(as_text=True)
    tracker = between(season, '<main id="main" class="wrap">', '</main>')
    tracker = tracker.replace('<a href="/api/season/2027">View season data as JSON</a>', '')
    page = page.replace('</main>', '</main><div id="tracker" class="wrap" hidden>' + tracker + '</div>')
    page = page.replace('href="/season/2027#squads"', 'href="#squads"').replace(
        'href="/season/2027"', 'href="#tracker"').replace('href="/"', 'href="#main"')
    page = page.replace('Choose two IPL teams to compare their form and win chances.',
                        'Offline snapshot · Choose two teams and select Update prediction. Season data stays fixed until you export again.')
    css = (ROOT / 'static/site.css').read_text().replace('url(stadium.jpg)', f"url({asset('stadium.jpg')})")
    page = page.replace('<link rel="stylesheet" href="/static/site.css?v=20261216">',
                        '<style>' + css + '#tracker{padding-top:30px}</style>')
    page = page.replace('<script defer src="/static/fixture.js?v=20261216"></script>', '')
    data = {}
    # Ground changes only the model comparison. Toss adds a separate panel.
    for a, b in itertools.permutations(clubs, 2):
        row = data.setdefault(a, {})[b] = {'grounds': {}, 'toss': {'unknown': ''}}
        for home, toss in [('neutral','unknown'), ('a','unknown'), ('b','unknown')] + [
                ('neutral', x) for x in ('a_bat','a_field','b_bat','b_field')]:
            response = client.post('/', data=dict(a=a, b=b, home=home, toss=toss))
            if response.status_code != 200:
                raise ValueError((a, b, home, toss))
            html = response.get_data(as_text=True)
            analysis = html.split('<div id="analysis">', 1)[1]
            if toss != 'unknown':
                row['toss'][toss] = analysis.split('<div class="grid">', 1)[0]
                continue
            row['grounds'][home] = analysis.split('</main>', 1)[0].rstrip().removesuffix('</div>').rstrip().removesuffix('</div>')
            row['score'] = between(html, 'aria-label="Estimated win chances">', '<div id="fixture-notice"').rstrip().removesuffix('</div>')
            row['dots'] = re.findall(r'<div class="formdots"[^>]*>(.*?)</div>', html)
    logos = {f'/static/logos/{v[0]}.svg': asset(f'logos/{v[0]}.svg') for v in clubs.values()}
    # Include both the initially visible portrait and all team selection options.
    # Static hosts and standalone HTML cannot resolve Flask's /static/players URLs.
    for path in (ROOT / 'static/players').glob('*.png'):
        page = page.replace(f'/static/players/{path.name}', asset(f'players/{path.name}'))
    page = page.replace('/static/ball.svg', asset('ball.svg'))
    payload = json.dumps(dict(data=data, logos=logos, clubs=clubs)).replace('<', r'\u003c')
    js = (ROOT / 'static/fixture.js').read_text() + '\n' + (ROOT / 'static/offline.js').read_text()
    return page.replace('</body>', '<script id="snapshot" type="application/json">' + payload +
                        '</script><script>' + js + '</script></body>')


if __name__ == '__main__':
    (ROOT / 'IPL-preview.html').write_text(build(), encoding='utf-8')
