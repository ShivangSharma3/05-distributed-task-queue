"""Submit a batch of real jobs to the running local lab."""
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import httpx


def main():
    with httpx.Client(base_url="http://127.0.0.1:8004", trust_env=False) as client:
        def submit(index):
            body = {"task": "slug", "text": f"Queue test {index}", "duration": 1}
            return client.post("/api/jobs", json=body).raise_for_status().json()["id"]

        start = time.monotonic()
        with ThreadPoolExecutor(6) as pool:
            pending = set(pool.map(submit, range(12)))
        if len(pending) != 12:
            raise SystemExit("Expected 12 distinct jobs")
        counts = Counter()
        while pending and time.monotonic() - start < 60:
            time.sleep(0.3)
            for job_id in list(pending):
                job = client.get("/api/jobs/" + job_id).raise_for_status().json()
                if job["state"] == "done":
                    pending.remove(job_id)
                    counts[job["worker"]] += 1
        print(dict(counts), f"{time.monotonic() - start:.2f}s")
        if pending:
            raise SystemExit(f"Unfinished jobs: {len(pending)}")


if __name__ == "__main__":
    main()
