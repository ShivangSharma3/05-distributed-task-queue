import os
import sys
import time

import httpx

from .tasks import execute


def run(name):
    url = os.getenv("BROKER_URL", "http://127.0.0.1:8004")
    with httpx.Client(base_url=url, trust_env=False) as client:
        unavailable_since = None
        while True:
            try:
                job = client.post("/internal/claim", json={"name": name}).raise_for_status().json()
                unavailable_since = None
                if not job:
                    time.sleep(0.6)
                    continue
                report = {"lease": job["lease"]}
                time.sleep(job["duration"])
                try:
                    if job["attempt"] <= job["fail_first"]:
                        raise ValueError("Simulated failure for retry demonstration")
                    report["result"] = execute(job["task"], job["text"])
                except Exception as exc:
                    report["error"] = str(exc)[:500]
                client.post("/internal/finish/" + job["id"], json=report).raise_for_status()
            except httpx.ConnectError:
                # The broker may still be starting when workers first poll.
                if unavailable_since is None:
                    unavailable_since = time.monotonic()
                if time.monotonic() - unavailable_since >= 5:
                    print(f"{name}: waiting for broker", flush=True)
                time.sleep(1)
            except httpx.HTTPError as exc:
                print(f"{name}: {exc}", flush=True)
                time.sleep(1)


if __name__ == "__main__":
    run(sys.argv[1])
