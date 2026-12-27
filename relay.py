"""One supervised shop worker per experiment, with bounded recovery."""
import argparse
import json
import select
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CASES = ("healthy", "crash", "hang", "regression")
POLICIES = ("restart-only", "relay")


class Shop:
    def __init__(self, directory):
        self.db = str(Path(directory) / "orders.sqlite")
        self.worker = None
        self.launch("1")

    def close(self):
        if self.worker is not None:
            p = self.worker
            if p.poll() is None:
                p.terminate()
            try:
                p.wait(timeout=1)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
            p.stdin.close()
            p.stdout.close()
            self.worker = None

    def launch(self, version):
        self.close()
        self.version = version
        self.worker = subprocess.Popen(
            [sys.executable, str(ROOT / "inventory.py"), self.db, version],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)

    def request(self, message, timeout=1):
        p = self.worker
        p.stdin.write((json.dumps(message) + "\n").encode())
        if not select.select([p.stdout], [], [], timeout)[0]:
            raise TimeoutError
        line = p.stdout.readline()
        if not line:
            raise BrokenPipeError
        return json.loads(line)

    def probe(self):
        if self.worker.poll() is not None:
            return "exited"
        try:
            price = self.request("quote", 0.4)
        except TimeoutError:
            return "timeout"
        except BrokenPipeError:
            return "exited"
        return "ok" if price == 1299 else "wrong price"


def decide(signal, policy, version):
    if signal == "exited":
        return "restart"
    if policy == "relay":
        if signal == "timeout":
            return "restart"
        if signal == "wrong price" and version == "2":
            return "rollback"
    return "none"


def experiment(case, policy):
    with tempfile.TemporaryDirectory() as directory:
        shop = Shop(directory)
        try:
            shop.request({"order": "before"})
            if shop.probe() != "ok" or shop.request("count") != 1:
                raise RuntimeError("Preflight failed")
            old_pid = shop.worker.pid
            start = time.monotonic()
            if case == "crash":
                shop.worker.kill()
                shop.worker.wait()
            elif case == "hang":
                shop.worker.stdin.write(b'"hang"\n')
            elif case == "regression":
                shop.launch("2")
            signal = shop.probe()
            detected = time.monotonic()
            action = decide(signal, policy, shop.version)
            if action != "none":
                shop.launch("1" if action == "rollback" else shop.version)
            verified = False
            if signal == "ok" or action != "none":
                if shop.probe() == "ok" and shop.request("count") == 1:
                    for key in ("before", "after", "after"):
                        shop.request({"order": key})
                    verified = shop.request("count") == 2 and shop.probe() == "ok"
            elapsed = round((time.monotonic() - start) * 1000, 2)
            return dict(case=case, policy=policy, signal=signal, action=action,
                        verified=verified, detection_ms=round((detected-start)*1000, 2),
                        recovery_ms=elapsed if verified and case != "healthy" else None,
                        initial_pid=old_pid, final_pid=shop.worker.pid)
        finally:
            shop.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", choices=CASES)
    parser.add_argument("--repeat", type=int, default=1)
    args = parser.parse_args()
    if args.repeat < 1:
        parser.error("repeat must be positive")
    rows = []
    for _ in range(args.repeat):
        for case in ([args.case] if args.case else CASES):
            for policy in POLICIES:
                row = experiment(case, policy)
                rows.append(row)
                print(f"{case:12} {policy:14} {row['signal']:12} {row['action']:10}",
                      "PASS" if row["verified"] else "UNRESOLVED",
                      f"{row['recovery_ms']} ms" if row["recovery_ms"] else "", flush=True)
    target = ROOT / "reports"
    target.mkdir(exist_ok=True)
    (target / "latest.json").write_text(json.dumps(rows, indent=2))
    sys.exit(int(any(not r["verified"] for r in rows if r["policy"] == "relay")))
