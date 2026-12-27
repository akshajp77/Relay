"""Independent one-shot observer/controller and catalog injector for Relay's local lab."""
import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from guard import CATALOG, docker, inspect_service, probe

API = "/api/products?currencyCode=USD"


def log(event, **details):
    line = json.dumps(dict(at=datetime.now(timezone.utc).isoformat(), event=event, **details))
    print(line, flush=True)
    with report.open("a") as out:
        print(line, file=out)


def observe(target):
    home, api = probe("/"), probe(API)
    state = inspect_service(CATALOG)
    if state["id"] != target:
        raise RuntimeError("Catalog replaced. Aborting.")
    return state, home["status"], api["status"]


def healthy(state, home, api):
    return (state["state"] == "running" and state["health"] == "healthy"
            and home == api == "ok")


def watch(initial, apply):
    target = initial["id"]
    log("ARMED" if apply else "READ_ONLY", target=target, window_seconds=120)
    end = time.monotonic() + 120
    streak = 0
    while time.monotonic() < end:
        state, home, api = observe(target)
        if state["started"] != initial["started"]:
            log("External restart detected. Disarming.")
            return 2
        if state["state"] == "exited" and home == "ok" and api != "ok":
            if not streak:
                first = time.monotonic()
            streak += 1
        else:
            streak = 0
        log("sample", container=state["state"], storefront=home, catalog=api, failures=streak)
        if streak == 3:
            if not apply:
                log("Would start catalog")
                return 0
            if time.monotonic() >= end or inspect_service(CATALOG) != state:
                log("Expired or state changed. Disarming.")
                return 2
            log("START", target=target)
            docker("start", target)
            deadline = time.monotonic() + 90
            good = 0
            while time.monotonic() < deadline:
                current, home, api = observe(target)
                good = good+1 if healthy(current, home, api) and current["started"] != initial["started"] else 0
                log("verify", health=current["health"], catalog=api, successes=good)
                if good == 2:
                    log("RECOVERED", seconds_since_first_failed_sample=round(time.monotonic()-first,3))
                    return 0
                time.sleep(2)
            log("Verification timed out. No retry.")
            return 1
        time.sleep(2)
    log("Window expired")
    return 2


def inject(initial):
    target = initial["id"]
    log("Injecting catalog outage", target=target)
    try:
        docker("stop","--timeout","5",target)
        deadline = time.monotonic()+45
        while time.monotonic() < deadline:
            current = inspect_service(CATALOG)
            if current["id"] != target:
                raise RuntimeError("Catalog replaced")
            if current["state"] == "running" and current["started"] != initial["started"]:
                log("External start observed. Check controller for verification.")
                return 0
            time.sleep(1)
    finally:
        # No dependency on the observer or its logs for emergency cleanup.
        try:
            if docker("inspect","--type","container","--format","{{.State.Status}}",target) == "exited":
                docker("start",target)
                log("FALLBACK START. Exclude this trial.")
        except Exception:
            print("Check Docker Desktop. If stopped, run docker start",target)
            raise
    return 2


def main():
    global report
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="role",required=True)
    sub.add_parser("watch").add_argument("--apply",action="store_true",
        help="For 120 seconds allow one start of the previously healthy catalog if it exits")
    sub.add_parser("inject").add_argument("--execute",action="store_true",required=True)
    args = parser.parse_args()
    report = Path(__file__).resolve().parent/"reports"/(args.role+".jsonl")
    report.parent.mkdir(exist_ok=True)
    endpoint = os.environ.get("DOCKER_HOST") or docker("context","inspect","--format","{{.Endpoints.docker.Host}}")
    if not endpoint.startswith("unix://"):
        raise RuntimeError("Use a local Docker socket")
    os.environ.pop("DOCKER_CONTEXT",None)
    os.environ["DOCKER_HOST"] = endpoint
    initial = inspect_service(CATALOG)
    sample = observe(initial["id"])
    if sample[0] != initial or not healthy(*sample):
        raise RuntimeError("Need stable healthy catalog and storefront. No action taken.")
    return watch(initial,args.apply) if args.role == "watch" else inject(initial)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130)
