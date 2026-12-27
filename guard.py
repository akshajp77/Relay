"""Run beside observe.py. Default is read-only. --apply permits one catalog restart per run."""
import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import time

from observe import probe

CATALOG = "product-catalog"


def docker(*args):
    return subprocess.run(["docker", *args], capture_output=True, text=True,
                          check=True, timeout=30).stdout.strip()


def inspect_service(name):
    # Only collect status and identity, never container environment variables.
    fmt = ('{{.Id}} {{index .Config.Labels "com.docker.compose.project"}} '
           '{{index .Config.Labels "com.docker.compose.service"}} '
           '{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}} '
           '{{.RestartCount}} {{.State.StartedAt}}')
    cid, project, service, state, health, count, started = docker(
        "inspect", "--type", "container", "--format", fmt, name).split()
    if (project, service) != ("relaylab", name):
        raise ValueError("Unexpected project or service")
    return dict(id=cid, state=state, health=health, restarts=int(count), started=started)


def eligible(container, api, home):
    return (container["state"] == "running" and container["health"] == "unhealthy"
            and api != "ok" and home == "ok")


def emit(**data):
    line = json.dumps(dict(at=datetime.now(timezone.utc).isoformat(), **data))
    print(line, flush=True)
    with LOG.open("a") as out:
        print(line, file=out)


def run(apply):
    endpoint = os.environ.get("DOCKER_HOST") or docker(
        "context", "inspect", "--format", "{{.Endpoints.docker.Host}}")
    if not endpoint.startswith("unix://"):
        raise ValueError("Select a local Docker Desktop socket")
    os.environ.pop("DOCKER_CONTEXT", None)
    os.environ["DOCKER_HOST"] = endpoint
    previous, streak, deadline = None, 0, None
    while True:
        home = probe("/")
        api = probe("/api/products?currencyCode=USD")
        cat = inspect_service(CATALOG)
        checkout = inspect_service("checkout")
        if previous != cat:
            streak = 0
        previous = cat
        bad = eligible(cat, api["status"], home["status"])
        streak = streak + 1 if bad else 0
        emit(mode="apply" if apply else "dry-run", storefront=home, catalog=api,
             health=cat["health"], restarts=cat["restarts"],
             checkout=checkout["health"], checkout_restarts=checkout["restarts"],
             consecutive_failures=streak)
        if deadline is not None:
            if (cat["id"] == target and cat["started"] != old_start
                    and cat["health"] == "healthy" and cat["state"] == "running"
                    and api["status"] == home["status"] == "ok"):
                emit(result="Recovery verified")
                return 0
            if time.monotonic() >= deadline:
                emit(result="Recovery unverified after 90 seconds. No retry.")
                return 1
        elif streak == 3:
            if not apply:
                emit(result="Would restart product-catalog. Dry run only.")
            elif inspect_service(CATALOG) == cat:
                target, old_start = cat["id"], cat["started"]
                emit(action="Restarting product-catalog once", id=target)
                docker("restart", "--timeout", "10", target)
                deadline = time.monotonic() + 90
        time.sleep(5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Allow one catalog restart")
    LOG = Path(__file__).resolve().parent / "reports" / "guard.jsonl"
    LOG.parent.mkdir(exist_ok=True)
    try:
        raise SystemExit(run(parser.parse_args().apply))
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise SystemExit(getattr(error, "stderr", None) or str(error))
