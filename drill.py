"""Opt-in outage drill for the local Relay Astronomy Shop only."""
import argparse
import os
import time
from pathlib import Path

import guard
from guard import CATALOG, docker, inspect_service, probe, emit

API = "/api/products?currencyCode=USD"


def catalog_state(target):
    current = inspect_service(CATALOG)
    if current["id"] != target:
        raise RuntimeError("Catalog container changed during drill")
    return current


def drill(execute=False):
    endpoint = os.environ.get("DOCKER_HOST") or docker(
        "context", "inspect", "--format", "{{.Endpoints.docker.Host}}")
    if not endpoint.startswith("unix://"):
        raise ValueError("Use a local Docker Desktop socket")
    os.environ.pop("DOCKER_CONTEXT", None)
    os.environ["DOCKER_HOST"] = endpoint
    initial = inspect_service(CATALOG)
    target = initial["id"]
    if (initial["state"] != "running" or initial["health"] != "healthy"
            or probe("/")["status"] != "ok" or probe(API)["status"] != "ok"):
        raise RuntimeError("Preflight failed. No fault injected.")
    emit(stage="preflight", service=CATALOG, status="healthy", execute=execute)
    if not execute:
        return 0
    start = time.monotonic()
    failures = 0
    try:
        docker("stop", "--timeout", "5", target)
        for attempt in range(4):
            current = catalog_state(target)
            if current["state"] != "exited":
                break
            api = probe(API)
            failures = failures + 1 if api["status"] != "ok" else 0
            emit(stage="observe", catalog=api, consecutive_failures=failures)
            if failures >= 3:
                break
            time.sleep(1)
    finally:
        # Restore only the exact container this experiment deliberately stopped.
        try:
            # Cleanup must still run when inspection fails. ID was validated at preflight.
            docker("start", target)
        except Exception:
            print("Check Docker Desktop. If still stopped, run: docker start", target)
            raise
    restored = time.monotonic()
    emit(stage="restore", reason="detected" if failures >= 3 else "safety cleanup")
    while time.monotonic() - restored < 90:
        current = catalog_state(target)
        if (current["state"] == "running" and current["health"] == "healthy"
                and current["started"] != initial["started"]
                and probe(API)["status"] == "ok" and probe("/")["status"] == "ok"):
            now = time.monotonic()
            emit(result="PASS" if failures >= 3 else "INCONCLUSIVE", recovered=True,
                 total_seconds=round(now-start, 3), verification_seconds=round(now-restored, 3))
            return 0 if failures >= 3 else 2
        time.sleep(2)
    emit(result="Recovery unverified", service=CATALOG)
    return 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true", help="Briefly stop and restore product-catalog")
    guard.LOG = Path(__file__).resolve().parent / "reports" / "drill.jsonl"
    guard.LOG.parent.mkdir(exist_ok=True)
    raise SystemExit(drill(parser.parse_args().execute))
