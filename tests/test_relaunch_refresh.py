"""The refresh chain must keep going, never run twice and never loop without waiting."""
from pathlib import Path
import json
import subprocess

import pytest

from scripts import relaunch_refresh as chain


class GitHub:
    def __init__(self, *runs):
        self.runs, self.sent = runs, []

    def __call__(self, *args):
        if args[0] == '-X':
            self.sent.append(args)
            return ''
        return json.dumps({'workflow_runs': [{'id': i, 'status': s} for i, s in self.runs]})


def test_next_link_starts_when_only_this_run_is_active():
    github = GitHub((7, 'in_progress'), (6, 'completed'))
    assert chain.next_link(0, 900, '7', github) == 'Next link started'
    assert len(github.sent) == 1 and 'relance.yml/dispatches' in github.sent[0][2]


@pytest.mark.parametrize('status', ['waiting', 'pending', 'queued', 'in_progress'])
def test_a_second_chain_never_starts(status):
    github = GitHub((8, status), (7, 'in_progress'))
    chain.next_link(0, 900, '7', github)
    assert github.sent == []


def test_missing_timer_stops_the_chain():
    github = GitHub((7, 'in_progress'))
    assert 'no wait timer' in chain.next_link(0, 20, '7', github)
    assert github.sent == []


def test_collection_uses_recovery_and_never_overlaps():
    github = GitHub((3, 'completed'))
    chain.collect(github)
    assert 'pages.yml/dispatches' in github.sent[0][2] and 'inputs[recovery]=true' in github.sent[0]
    busy = GitHub((4, 'in_progress'))
    chain.collect(busy)
    assert busy.sent == []


def test_temporary_api_errors_are_retried_then_reported():
    attempts, waits = [], []

    def flaky():
        attempts.append(1)
        if len(attempts) < 3:
            raise subprocess.CalledProcessError(1, 'gh')
        return 'ok'

    assert chain.with_retries(flaky, waits.append) == 'ok' and waits == [5, 20]

    def broken():
        raise subprocess.CalledProcessError(1, 'gh')

    with pytest.raises(subprocess.CalledProcessError):
        chain.with_retries(broken, waits.append)


def test_workflow_waits_and_always_starts_the_next_link():
    workflow = (Path(__file__).resolve().parents[1] / '.github/workflows/relance.yml').read_text(encoding='utf-8')
    assert 'name: relance-auto' in workflow and 'needs: start' in workflow
    assert "INTERNSHIPS_RECOVERY: 'true'" in workflow
    assert 'if: always()' in workflow.split('Start the next link')[1]
