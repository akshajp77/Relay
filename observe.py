"""Read-only Astronomy Shop probes. Run with --watch for continuous sampling."""
import argparse
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen


def probe(path):
    start = time.monotonic()
    try:
        with urlopen("http://localhost:8080" + path, timeout=3) as response:
            body = response.read()
        if path == "/":
            valid = b"hot-products" in body
        else:
            items = json.loads(body)
            valid = isinstance(items, list) and bool(items) and all(
                isinstance(item, dict) and item.get("id") and item.get("name")
                for item in items)
        return {"status": "ok" if valid else "invalid response",
                "ms": round((time.monotonic() - start)*1000, 1)}
    except (OSError, ValueError) as error:
        return {"status": "probe failed", "error": str(error)}


def containers():
    try:
        result = subprocess.run(
            ["docker", "ps", "-a", "--filter", "label=com.docker.compose.project=relaylab",
             "--format", "{{.Names}} {{.Status}}"], timeout=5, capture_output=True,
            text=True, check=True)
        return result.stdout.splitlines() or ["No relaylab containers found"]
    except (OSError, subprocess.SubprocessError) as exc:
        return ["Docker unavailable", getattr(exc, "stderr", None) or str(exc)]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    log = Path(__file__).resolve().parent / "reports" / "observations.jsonl"
    log.parent.mkdir(exist_ok=True)
    while True:
        sample = dict(at=datetime.now(timezone.utc).isoformat(), storefront=probe("/"),
                      catalog=probe("/api/products?currencyCode=USD"), docker=containers())
        print(json.dumps(sample, indent=2), flush=True)
        with log.open("a") as dest:
            print(json.dumps(sample), file=dest)
        if not args.watch:
            break
        time.sleep(5)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
