"""Start three independent worker processes and the local broker."""
import subprocess
import sys

import uvicorn


if __name__ == "__main__":
    workers = []
    try:
        for name in ("atlas", "nova", "orbit"):
            workers.append(subprocess.Popen([sys.executable, "-m", "task_queue.worker", name]))
        uvicorn.run("core.main:app", port=8004, access_log=False)
    finally:
        for worker in workers:
            worker.terminate()
        for worker in workers:
            worker.wait()
