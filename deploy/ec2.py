"""Package and install the existing Flask service on a dedicated Ubuntu EC2 host."""
import argparse
from contextlib import closing
import ipaddress
from pathlib import Path
import sqlite3
import subprocess
import tarfile
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[1]


def package(target):
    with tempfile.TemporaryDirectory() as tmp, tarfile.open(target, "w:gz") as tar:
        for pattern in ("Dockerfile", ".dockerignore", "compose.yaml", "requirements.txt",
                        "app.py", "build_dataset.py", "model_snapshot.json", "recency_results.json",
                        "src/ipl_predictor/*.py", "templates/*.html", "static/*.css", "static/*.js",
                        "static/*.svg", "static/*.jpg", "static/logos/*.svg", "sql/*.sql", "season2027/*.json"):
            for path in ROOT.glob(pattern):
                tar.add(path, path.relative_to(ROOT))
        for name in ("ipl_matches.sqlite", "season2027.sqlite"):
            source = ROOT / "data/processed" / name
            if not source.exists() and name == "season2027.sqlite":
                continue
            dest = Path(tmp) / name
            with closing(sqlite3.connect(source.as_uri()+"?mode=ro", uri=True)) as db, closing(sqlite3.connect(dest)) as copy:
                db.backup(copy)
                if copy.execute("PRAGMA quick_check").fetchone() != ("ok",):
                    raise ValueError(f"Invalid snapshot: {name}")
            tar.add(dest, "data/processed/"+name)


INSTALL = """set -eu
cloud-init status --wait
umask 022
cd "$HOME"
mkdir -p ipl/releases
release="ipl/releases/$1"
mkdir "$release"
tar -xzf "$1.tar.gz" -C "$release"
rm -- "$1.tar.gz"
cd "$release"
chmod 755 data/processed
chmod 644 data/processed/*.sqlite
printf 'services:\n  web:\n    restart: unless-stopped\n' > compose.override.yaml
sudo docker compose -p ipl up --build --wait --wait-timeout 120
curl -fsS http://127.0.0.1:5050/metrics -o /dev/null
curl -fsS http://127.0.0.1:5050/season/2027 -o /dev/null
curl -fsS http://127.0.0.1:5050/predict -H 'Content-Type: application/json' -d '{"team_a":"Mumbai Indians","team_b":"Chennai Super Kings"}' -o /dev/null
echo "IPL service healthy in $release"
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ip", type=ipaddress.IPv4Address)
    parser.add_argument("key", type=Path, help="Local path to the EC2 private key")
    args = parser.parse_args()
    host = f"ubuntu@{args.ip}"
    options = ["-i", str(args.key.expanduser().resolve(strict=True)), "-o", "IdentitiesOnly=yes"]
    release = uuid.uuid4().hex
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "release.tar.gz"
        package(archive)
        subprocess.run(["scp", *options, str(archive), f"{host}:{release}.tar.gz"], check=True)
        subprocess.run(["ssh", *options, host, "bash -s -- "+release],
                       input=INSTALL.encode(), check=True)
    print("Open http://127.0.0.1:5055 while this tunnel is running. Ctrl+C closes the tunnel.")
    subprocess.run(["ssh", *options, "-o", "ExitOnForwardFailure=yes", "-N", "-L",
                    "127.0.0.1:5055:127.0.0.1:5050", host], check=True)


if __name__ == "__main__":
    main()
