# Dispatch · Distributed Task Queue

Submit text-processing jobs, track their progress and experiment with failure recovery. A FastAPI broker stores work in SQLite. Three independent Python workers pull tasks over HTTP. The dashboard shows worker activity, retries, dead letters and results.

## Run the lab

Use Python 3.11+ from the repository root.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python run.py
```

Open [Dispatch](http://127.0.0.1:8004/ui/) or [Swagger UI](http://127.0.0.1:8004/docs). Wait for three online workers. Ctrl+C stops the processes. The SQLite file survives a restart.

Alternatively, run `docker compose up --build`. Compose runs the broker and three workers in separate containers. Only port 8004 on localhost is published. A named volume holds the database.

## Try a job

Click **Queue job** with the sample text. Watch the selected job change from queued to running to done. Select any recent row to inspect the output. The **Start after** and **Work time** fields use seconds. Work time simulates processing latency.

| Experiment | Settings | Expected behavior |
| --- | --- | --- |
| Scheduling | Start after 10 | The job stays scheduled until eligible. |
| Automatic retry | Initial failures 1, max attempts 3 | The first failure triggers a two-second backoff. Attempt two succeeds. |
| Dead letter | Initial failures 2, max attempts 2 | The failed job stops retrying and appears under dead. |
| Deduplication | Submit identical settings twice with key demo-01 | Both submissions return the same job ID. Changing the payload with that key returns 409. |

The dashboard lists the 50 newest jobs. Counts cover all stored jobs. Filters operate on the recent list. The dead-letter queue is a terminal state in the same table.

## HTTP API

```bash
curl -i http://127.0.0.1:8004/api/jobs \
  -H 'Content-Type: application/json' -H 'Idempotency-Key: demo-slug-01' \
  -d '{"task":"slug","text":"My first distributed queue","duration":1}'
```

| Endpoint | Behavior |
| --- | --- |
| POST /api/jobs | Returns 202 and a job ID. Choose analyze, slug or unique-lines. |
| GET /api/jobs/{id} | Returns state, attempt count, worker, error and result. |
| GET /api/overview | Returns recent work, queue totals and worker activity. |
| POST /internal/claim | Leases one eligible job to a worker. |
| POST /internal/finish/{id} | Accepts the current lease holder's result or error. |

## Architecture

```mermaid
flowchart LR
    Dashboard --> Broker[FastAPI broker]
    Broker --> DB[(SQLite)]
    Atlas -->|Claim and finish| Broker
    Nova -->|Claim and finish| Broker
    Orbit -->|Claim and finish| Broker
```

Each claim creates a 15-second lease. An expired lease becomes a failed attempt. Backoff doubles from two seconds until the attempt budget is exhausted. Reprocessing is possible, so tasks should tolerate repeated execution. A single broker owns the SQLite database. This local teaching environment has unauthenticated worker and dashboard APIs. Keep it on a trusted network and use sample text.

## Source layout

| Location | Purpose |
| --- | --- |
| run.py and core/main.py | Local process launcher and ASGI entry point |
| task_queue/api.py and models.py | HTTP endpoints and validation |
| task_queue/broker.py | Transactions, leases, scheduling, duplicate handling and recovery |
| task_queue/worker.py and tasks.py | Polling loop and text operations |
| frontend/ | Standalone HTML, CSS and JavaScript |
| tests/unit/ and tests/integration/ | Broker, task and API verification |
| benchmarks/throughput.py | Live batch completion test |

Run `python -m pytest -q` for isolated tests. With the lab running, execute `./.venv/bin/python -m benchmarks.throughput` from a second terminal. It creates 12 one-second jobs and prints completion counts by worker and end-to-end elapsed time. To add a worker, run `./.venv/bin/python -m task_queue.worker comet` with a unique name. BROKER_URL selects the HTTP endpoint and QUEUE_DB selects the broker's SQLite file.
