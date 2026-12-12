"""Request policy for the public Flask demo."""
from collections import deque
from math import ceil
from secrets import token_urlsafe
from threading import Lock
from time import monotonic

from flask import g, request

HOME = ("neutral", "a", "b")
TOSS = ("unknown", "a_bat", "a_field", "b_bat", "b_field")


def validate(data, teams, first="team_a", second="team_b"):
    if not isinstance(data, dict) or not all(isinstance(data.get(k), str) for k in (first, second)):
        return "Provide two team names."
    if set(data) - {first, second, "home", "toss"}:
        return "Unexpected input field."
    if data[first] == data[second] or any(data[k] not in teams for k in (first, second)):
        return "Choose two different teams from the 2027 season."
    if data.get("home", "neutral") not in HOME:
        return "Choose neutral, a or b for home."
    if data.get("toss", "unknown") not in TOSS:
        return "Choose unknown, a_bat, a_field, b_bat or b_field for toss."
    return None


def install(app):
    app.config.update(MAX_CONTENT_LENGTH=8192, MAX_FORM_MEMORY_SIZE=8192,
                      MAX_FORM_PARTS=8, SUBMISSIONS_PER_MINUTE=120)
    # Shared across threads in this worker, independent of proxy headers.
    recent = deque()
    lock = Lock()

    @app.before_request
    def protect():
        g.nonce = token_urlsafe(24)
        if request.content_length and request.content_length > app.config["MAX_CONTENT_LENGTH"]:
            return failure(413, "Request body exceeds 8 KiB.")
        if request.method == "POST" and request.endpoint in ("predict", "index"):
            with lock:
                now = monotonic()
                while recent and recent[0] <= now - 60:
                    recent.popleft()
                if len(recent) >= app.config["SUBMISSIONS_PER_MINUTE"]:
                    wait = max(1, ceil(60 - (now - recent[0])))
                    response = failure(429, "Too many submissions. Please try again shortly.")
                    response.headers["Retry-After"] = str(wait)
                    return response
                recent.append(now)

    def failure(status, message):
        if request.path == "/":
            response = app.response_class(message, mimetype="text/plain")
        else:
            response = app.json.response(error=message)
        response.status_code = status
        return response

    @app.errorhandler(413)
    def too_large(error):
        return failure(413, "Request body exceeds the permitted size.")

    @app.errorhandler(500)
    def internal_error(error):
        return failure(500, "The service encountered an error. Please try again later.")

    @app.after_request
    def headers(response):
        h = response.headers
        h["X-Content-Type-Options"] = "nosniff"
        h["X-Frame-Options"] = "DENY"
        h["Referrer-Policy"] = "strict-origin-when-cross-origin"
        h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if response.mimetype == "text/html":
            nonce = getattr(g, "nonce", None)
            scripts = "'self'" + (f" 'nonce-{nonce}'" if nonce else "")
            h["Content-Security-Policy"] = (
                f"default-src 'self'; script-src {scripts}; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data:; font-src 'self' data:; connect-src 'self'; "
                "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        if response.status_code >= 400 or request.method == "POST":
            h["Cache-Control"] = "no-store"
        return response
