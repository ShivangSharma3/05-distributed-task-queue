from concurrent.futures import ThreadPoolExecutor

import pytest

from task_queue.broker import Broker, Conflict
from task_queue.models import Job, Report
from task_queue.tasks import execute


@pytest.fixture
def setup(tmp_path):
    now = [100]
    return Broker(tmp_path / "jobs.db", lambda: now[0]), now


def job(**kwargs):
    return Job(task="slug", text="Hello world", **kwargs)


def test_delay_and_restart(setup):
    broker, now = setup
    item = broker.submit(job(delay=10), None)
    assert broker.claim("a") is None
    now[0] += 10
    assert Broker(broker.path, broker.clock).claim("b")["id"] == item["id"]


def test_concurrent_claim(setup):
    broker, _ = setup
    broker.submit(job(), None)
    with ThreadPoolExecutor(8) as pool:
        assert sum(bool(x) for x in pool.map(broker.claim, list("abcdefgh"))) == 1


def test_duplicate_submit(setup):
    broker, _ = setup
    with ThreadPoolExecutor(6) as pool:
        ids = list(pool.map(lambda _: broker.submit(job(), "same")["id"], range(12)))
    assert len(set(ids)) == 1
    with pytest.raises(Conflict):
        broker.submit(job(delay=5), "same")


def test_crash_recovery_rejects_late_result(setup):
    broker, now = setup
    item = broker.submit(job(), None)
    stale = broker.claim("a")
    now[0] += 15
    assert broker.get(item["id"])["state"] == "retry"
    now[0] += 2
    fresh = broker.claim("b")
    assert fresh["attempt"] == 2
    with pytest.raises(Conflict):
        broker.finish(item["id"], Report(lease=stale["lease"], result="stale"))
    broker.finish(item["id"], Report(lease=fresh["lease"], result="ok"))
    assert broker.get(item["id"])["result"] == "ok"


def test_backoff_and_dead_letter(setup):
    broker, now = setup
    item = broker.submit(job(), None)
    for i in range(3):
        claimed = broker.claim("a")
        broker.finish(item["id"], Report(lease=claimed["lease"], error="oops"))
        now[0] += 2 ** (i + 1) - 1
        assert broker.claim("a") is None
        now[0] += 1
    assert broker.get(item["id"])["state"] == "dead"
    assert broker.claim("a") is None


@pytest.mark.parametrize("task,text,expected", [
    ("analyze", "hi HI", "2 words · 5 characters\nTop words: hi (2)"),
    ("slug", "A tiny Project!", "a-tiny-project"),
    ("unique-lines", "a\nb\na", "a\nb"),
])
def test_tasks(task, text, expected):
    assert execute(task, text) == expected
