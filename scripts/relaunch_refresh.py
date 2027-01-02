"""Start a collection, or the next link of the refresh chain (relance.yml).

`next` refuses to continue when the environment timer did not hold the job:
GitHub creates a missing environment without any timer, and the chain would
then restart itself every few seconds.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time

REPOSITORY = "caruanatheo-beep/Internships-Offres"
COLLECTION, CHAIN = "pages.yml", "relance.yml"
MINIMUM_WAIT = 5 * 60
RETRY_DELAYS = (5, 20, 60)


def api(*args: str) -> str:
    return subprocess.run(["gh", "api", *args], check=True, capture_output=True, text=True, timeout=30).stdout


def active_runs(workflow: str, call=api) -> set[str]:
    """Runs of a workflow that are not finished, whatever they are waiting for."""
    runs = json.loads(call(f"repos/{REPOSITORY}/actions/workflows/{workflow}/runs?per_page=30"))["workflow_runs"]
    return {str(run["id"]) for run in runs if run["status"] != "completed"}


def dispatch(workflow: str, *inputs: str, call=api) -> None:
    call("-X", "POST", f"repos/{REPOSITORY}/actions/workflows/{workflow}/dispatches", "-f", "ref=main", *inputs)


def collect(call=api) -> str:
    if active_runs(COLLECTION, call):
        return "A collection is already running"
    dispatch(COLLECTION, "-f", "inputs[recovery]=true", call=call)
    return "Collection started"


def next_link(started_at: float, now: float, run_id: str, call=api) -> str:
    if now - started_at < MINIMUM_WAIT:
        return ("::warning::Chain stopped: the relance-auto environment has no wait timer. "
                "Set it to 15 minutes in Settings > Environments.")
    if active_runs(CHAIN, call) - {run_id}:
        return "Another link is already waiting"
    dispatch(CHAIN, call=call)
    return "Next link started"


def with_retries(action, sleep=time.sleep) -> str:
    for delay in (*RETRY_DELAYS, None):
        try:
            return action()
        except (subprocess.SubprocessError, OSError, ValueError, KeyError) as exc:
            if delay is None:
                raise
            print(f"GitHub API call failed ({type(exc).__name__}); retrying in {delay} s")
            sleep(delay)
    raise AssertionError("unreachable")


if __name__ == "__main__":
    if sys.argv[1:] == ["collect"]:
        print(with_retries(collect))
    elif sys.argv[1:] == ["next"]:
        started = float(os.environ["STARTED_AT"])
        print(with_retries(lambda: next_link(started, time.time(), os.environ["GITHUB_RUN_ID"])))
    else:
        raise SystemExit("usage: relaunch_refresh.py collect|next")
