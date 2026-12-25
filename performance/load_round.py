import csv
import json
import sys
from pathlib import Path
from time import perf_counter

from gevent.event import Event
from locust import HttpUser, constant, task
from locust.env import Environment

from performance.dataset import (
    BASE_URL, ERROR_LIMIT, ERROR_MIN_REQUESTS, ITEMS, LIMIT, MAX_USERS, SCENARIOS, TIMEOUT,
)


RAW_FIELDS = ("elapsed_seconds", "response_ms", "http_status", "error")


def load_round(config):
    users = config["users"]
    if not 1 <= users <= MAX_USERS:
        raise ValueError(f"users 必须在 1–{MAX_USERS} 之间")
    offset = SCENARIOS[config["scenario"]]
    destination = Path(config["destination"])
    abort = Event()
    samples = []
    warmup_start = perf_counter()
    sample_start = None
    sample_deadline = None
    warmup_count = warmup_errors = sample_errors = 0

    class ItemReader(HttpUser):
        host = BASE_URL
        wait_time = constant(0)

        def on_start(self):
            self.client.trust_env = False

        @task
        def read_items(self):
            with self.client.get(
                ITEMS, params={"skip": offset, "limit": LIMIT}, name=ITEMS,
                headers=config["headers"], timeout=TIMEOUT, allow_redirects=False,
                context={"started": perf_counter()}, catch_response=True,
            ) as response:
                if response.status_code and response.status_code != 200:
                    response.failure(f"HTTP {response.status_code}")

    environment = Environment(user_classes=[ItemReader], stop_timeout=0)
    runner = environment.create_local_runner()

    @environment.events.request.add_listener
    def record(response_time, response, exception, context, **_):
        nonlocal warmup_count, warmup_errors, sample_errors
        now = perf_counter()
        if sample_start is None:
            warmup_count += 1
            warmup_errors += bool(exception)
            if warmup_count >= ERROR_MIN_REQUESTS and warmup_errors / warmup_count > ERROR_LIMIT:
                abort.set()
        elif context["started"] >= sample_start and now <= sample_deadline:
            status = response.status_code if response is not None else 0
            error = str(exception) if exception else ""
            samples.append((round(now - sample_start, 6), round(response_time, 4), status, error))
            sample_errors += bool(exception)
            if len(samples) >= ERROR_MIN_REQUESTS and sample_errors / len(samples) > ERROR_LIMIT:
                abort.set()

    try:
        runner.start(users, spawn_rate=users)
        abort.wait(timeout=config["warmup_seconds"])
        sample_start = perf_counter()
        warmup_seconds = sample_start - warmup_start
        if not warmup_count or warmup_errors / warmup_count > ERROR_LIMIT or runner.user_count != users:
            abort.set()
        sample_deadline = sample_start + config["sample_seconds"]
        abort.wait(timeout=config["sample_seconds"])
        elapsed = min(perf_counter(), sample_deadline) - sample_start
    finally:
        runner.quit()

    failed = abort.is_set() or not samples or sample_errors / len(samples) > ERROR_LIMIT
    with destination.with_suffix(".csv").open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(RAW_FIELDS)
        writer.writerows(samples)
    destination.with_suffix(".json").write_text(json.dumps({
        "scenario": config["scenario"], "skip": offset, "limit": LIMIT, "users": users,
        "warmup_seconds": warmup_seconds, "warmup_requests": warmup_count,
        "warmup_errors": warmup_errors, "sample_seconds": elapsed,
        "requests": len(samples), "errors": sample_errors, "aborted": failed,
    }, indent=2) + "\n", encoding="utf-8")
    return int(failed)


if __name__ == "__main__":
    sys.exit(load_round(json.load(sys.stdin)))
