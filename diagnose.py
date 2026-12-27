"""Read-only incident analysis for Relay watch and observer JSONL logs."""
import argparse
import json
from datetime import datetime
from pathlib import Path

# Edges point from a symptom or caller to a possible dependency.
GRAPH = {
    "storefront": ["frontend-proxy"],
    "catalog-api": ["frontend-proxy", "product-catalog", "currency"],
    "frontend-proxy": ["frontend"],
    "product-catalog": ["astronomy-db"],
    "checkout": ["cart", "payment", "shipping", "product-catalog", "currency"],
    "cart": ["valkey-cart"],
    "recommendation": ["product-catalog"],
}


def dependencies(node):
    seen, stack = set(), [node]
    while stack:
        item = stack.pop()
        if item not in seen:
            seen.add(item)
            stack.extend(GRAPH.get(item, []))
    return seen


def evidence(row):
    for key, name in (("storefront", "storefront"), ("catalog", "catalog-api")):
        value = row.get(key)
        if isinstance(value, dict):
            value = value.get("status")
        if value in ("probe failed", "invalid response"):
            yield name, "failed probe"
    if row.get("container") == "exited":
        yield "product-catalog", "exited"
    if row.get("health") == "unhealthy":
        yield "product-catalog", "unhealthy"
    for line in row.get("docker", []):
        name, _, status = line.partition(" ")
        if status.startswith("Exited"):
            yield name, "exited"
        elif "(unhealthy)" in status:
            yield name, "unhealthy"


def rank(facts):
    ranked = []
    for name, (when, signals) in facts.items():
        explained = sorted(other for other in facts if name in dependencies(other) and other != name)
        earlier = sum(when <= facts[other][0] for other in explained)
        weight = max({"exited": 5, "unhealthy": 3, "failed probe": 1}[s] for s in signals)
        ranked.append(dict(component=name, evidence=sorted(signals), explains=explained,
                           first_seen=when.isoformat(), score=weight+2*len(explained)+earlier))
    return sorted(ranked, key=lambda r: (-r["score"], r["first_seen"], r["component"]))


def analyze(rows):
    facts = {}
    start = None
    for row in rows:
        event = row.get("event")
        now = datetime.fromisoformat(row["at"].replace("Z", "+00:00"))
        if event in ("ARMED", "READ_ONLY") and facts:
            yield dict(status="unverified", candidates=rank(facts))
            facts = {}
        for name, signal in evidence(row):
            if not facts:
                start = now
            facts.setdefault(name, (now, set()))[1].add(signal)
        if facts and event == "RECOVERED":
            yield dict(status="verified recovery", candidates=rank(facts),
                       first_symptom_to_verification_s=round((now-start).total_seconds(),3),
                       controller_seconds=row.get("seconds_since_first_failed_sample"))
            facts = {}
        elif facts and not event and all(isinstance(row.get(k),dict) and row[k].get("status")=="ok"
                                         for k in ("storefront","catalog")) and not list(evidence(row)):
            yield dict(status="probes normal again", candidates=rank(facts))
            facts = {}
    if facts:
        yield dict(status="unverified", candidates=rank(facts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path, nargs="?", default=Path("reports/watch.jsonl"))
    args = parser.parse_args()
    try:
        with args.log.open() as log:
            reports = list(analyze(json.loads(line) for line in log if line.strip()))
        print(json.dumps(reports, indent=2))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.error(str(error))
