# Relay
Relay monitors a local microservices shop, restores an exited catalog container during controlled experiments and ranks likely failure sources from recorded observations.

## Replay a real incident

```sh
python3 diagnose.py examples/catalog.jsonl
python3 -m unittest discover -v
```

The included watch log omits container identifiers and shifts the timestamps to a fictional date. The catalog API failed first. Two seconds later Docker reported the catalog had exited. Relay verified recovery 14.402 seconds after the first failed request and 12.362 seconds after the first qualifying exit sample.

Use python3 diagnose.py reports/watch.jsonl for your own controller history or pass reports/observations.jsonl for broader service coverage. Use one chronological log at a time. Analysis is read-only.

### How ranking works

The graph is a manually selected subset of Astronomy Shop dependencies. Only observed failures become candidates. An exit contributes 5 points, an unhealthy check 3, and a failed endpoint 1. Only the strongest signal counts. Each affected caller reachable through the graph adds 2 points and another 1 if the candidate appeared first or tied. Scores rank hypotheses within one incident. They are not probabilities. Logs alone cannot establish why a container exited, and simultaneous unrelated faults may be grouped.

## Local fault lab
 Python 3.10+ on macOS or Linux. No packages, keys, network or Docker needed for the first experiment.

## Run from this folder
```sh
python3 relay.py
python3 relay.py --case regression
python3 -m unittest -v
python3 relay.py --repeat 10
```
The last run replaces reports/latest.json. The original 80 observations are in benchmark.json. UNRESOLVED is expected for the restart-only policy when a process is still alive but faulty. The CLI returns failure if Relay fails verification.

## Follow the experiment
1. inventory.py starts in a child process with a temporary SQLite database. The controller submits an order and checks a known $12.99 quote.
2. The harness kills the child, stalls it, deploys a version returning 13 cents, or leaves it healthy.
3. relay.py probes the process over pipes. decide() gets the observed signal, policy and release version. It never receives the injected scenario name. The baseline only replaces exited workers. Relay also replaces a worker after a 400 ms timeout and reverts release 2 for a wrong quote.
4. Each trial allows one intervention. Verification checks the price, an existing order, a new order and duplicate retries. The child is stopped and the trial database discarded.

## Initial local results
Ten runs per case per policy. Relay recovered 10/10 crashes, 10/10 hangs and 10/10 bad releases. Restart-only recovered 10/10 crashes and 0/10 in both other groups. Both policies passed all healthy trials. Recovery time runs from the start of injection through verification, including the timeout or deployment. Null means healthy or unresolved.

The checks are deterministic and designed for this shop. These numbers do not predict performance on unfamiliar faults. A slow but healthy worker can trigger a false restart. This is a bounded experiment with a single probe after injection, not continuous monitoring. No AI model or automatic code edits are involved.

## Optional Astronomy Shop environment
Install and launch Docker Desktop with Compose v2, Git and Make. Allow about 3 GB RAM and 14 GB disk for minimal mode. Use a local Docker context on a development machine. The setup downloads upstream code and runs its Makefile. It may take several minutes.
```sh
sh astronomy.sh setup
sh astronomy.sh status
sh astronomy.sh stop
```
The wrapper requests the relaylab Compose project and prints the downloaded Git revision. It reuses shop/ on subsequent runs. Upstream instructions at https://opentelemetry.io/docs/demo/docker-deployment/

This optional environment is separate from the Python experiment. Docker startup and shutdown remain unverified here. The next milestone is a read-only observer that compares storefront responses with container state before enabling any remediation.

## Live recovery checkpoint (v0.5.0)

The existing relaylab Compose stack can stay in its original folder. Run Python from this Git checkout. Use python3 phase5.py watch for read-only observation. The optional apply mode can reverse an intentional catalog stop during its two-minute window. Use only on the dedicated demo. The controller handles one exited product catalog with a working storefront. It does not diagnose arbitrary incidents.

The validated drill lives in drill.py here. The old Downloads copy called drill.py has a cleanup bug. Do not use that old file.

## Development

After cloning, run git config --local core.hooksPath .githooks to enable staged-file tests. Run python3 -m unittest discover -v for local tests. The Docker interactions in these tests are mocked. GitHub Actions runs the suite on pushes and pull requests once published and enabled. Reports, credentials and the upstream shop stay outside version control.
