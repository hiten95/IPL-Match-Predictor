"""Bounded per-worker caches and timing for public, read-only responses."""
from functools import lru_cache, wraps
from gzip import compress
from hashlib import sha256
from time import perf_counter

from flask import g, request
from .dataset import ROOT


def version(path):
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    return stat.st_mtime_ns, stat.st_size, stat.st_ino


def ledger_version(path):
    return version(path), version(path.with_name(path.name + "-wal"))


def public_json(app, revision):
    """Cache serialized bytes only. Conditional request headers stay per request."""
    def decorate(view):
        @lru_cache(maxsize=2)
        def encoded(key):
            payload = app.json.response(view()).get_data()
            return payload, sha256(payload).hexdigest()

        @wraps(view)
        def serve():
            payload, tag = encoded(revision())
            response = app.response_class(payload, mimetype="application/json")
            response.set_etag(tag)
            response.cache_control.no_cache = True
            return response.make_conditional(request)
        return serve
    return decorate


def install(app):
    @app.before_request
    def start_timer():
        g.started = perf_counter()

    @app.after_request
    def finish(response):
        if request.endpoint == "static" and response.status_code in (200,304):
            response.cache_control.max_age = 3600
            response.cache_control.no_cache = None
            response.cache_control.public = True
        response.headers["Server-Timing"] = f"app;dur={(perf_counter()-g.started)*1000:.2f}"
        return response

    # Only serve known logo filenames. Distinct validators for each encoding.
    logos = {p.name:p for p in (ROOT / "static/logos").glob("*.svg")}

    @lru_cache(maxsize=32)
    def logo_bytes(name, stamp, gzip_ok):
        raw = logos[name].read_bytes()
        body = compress(raw, compresslevel=6, mtime=0) if gzip_ok else raw
        return body, sha256(body).hexdigest()

    @app.get("/static/logos/<name>")
    def logo(name):
        if name not in logos or request.headers.get("Range"):
            return app.send_static_file("logos/" + name)
        gzip_ok = request.accept_encodings.best_match(["gzip", "identity"]) == "gzip"
        body, tag = logo_bytes(name, version(logos[name]), gzip_ok)
        response = app.response_class(body, mimetype="image/svg+xml")
        response.vary.add("Accept-Encoding")
        if gzip_ok:
            response.headers["Content-Encoding"] = "gzip"
        response.set_etag(tag)
        response.cache_control.public = True
        response.cache_control.max_age = 86400
        return response.make_conditional(request)
