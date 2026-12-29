"""Lasting collection problems are emailed once per period; short blips are not."""
import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


health = load("alert_internships_health")
build = load("build_internships_pages")
NOW = datetime(2026, 12, 3, 12, tzinfo=timezone.utc)


def test_source_failure_streak_starts_once_and_resets_on_success(tmp_path):
    path = tmp_path / "source_failures.json"
    failing = {"A": {"status": "error"}, "B": {"status": "stale"}, "C": {"status": "ok"}}
    assert build.record_source_failures(failing, NOW, path) == []
    assert build.record_source_failures(failing, NOW + timedelta(hours=23), path) == []
    assert build.record_source_failures(failing, NOW + timedelta(days=1), path) == ["A", "B"]
    assert build.record_source_failures({"A": {"status": "ok"}, "B": {"status": "error"}},
                                        NOW + timedelta(days=2), path) == ["B"]
    assert set(json.loads(path.read_text())) == {"B"}
    assert build.record_source_failures({"A": {"status": "error"}}, NOW + timedelta(days=2), path) == []


def test_corrupt_failure_file_restarts_tracking(tmp_path):
    path = tmp_path / "source_failures.json"
    path.write_text("not json")
    assert build.record_source_failures({"A": {"status": "error"}}, NOW, path) == []


@pytest.mark.parametrize("failed,age,expected", [
    (True, timedelta(hours=3), {"collection"}),
    (True, None, {"collection"}),
    (True, timedelta(minutes=50), set()),
    (False, timedelta(hours=9), set())])
def test_collection_alert_only_after_two_stale_hours(failed, age, expected):
    found = health.problems(collection_failed=failed, age=age, failing_sources=[], fixtures_expiring=False)
    assert set(found) == expected


def test_sources_and_fixtures_are_reported():
    found = health.problems(collection_failed=False, age=None, failing_sources=["CACEIS"], fixtures_expiring=True)
    assert set(found) == {"sources", "fixtures"} and "CACEIS" in found["sources"]


def test_source_left_out_after_failed_tests_is_reported():
    found = health.problems(collection_failed=False, age=None, failing_sources=[], fixtures_expiring=False,
                            skipped_sources=["PIMCO"])
    assert set(found) == {"skipped"} and "PIMCO" in found["skipped"]


def test_alerts_repeat_only_after_their_period():
    found = {"collection": "x", "sources": "y"}
    sent = {"collection": (NOW - timedelta(hours=5)).isoformat(), "sources": (NOW - timedelta(days=1)).isoformat()}
    assert health.due(found, sent, NOW) == ["sources"]
    assert health.due(found, {"collection": "garbage"}, NOW) == ["collection", "sources"]


class State:
    def __init__(self, sent):
        self.sent, self.written = sent, None

    def read(self):
        return dict(self.sent)

    def write(self, sent):
        self.written = sent


@pytest.fixture
def run(monkeypatch):
    def go(results, sent, age=timedelta(hours=3)):
        state, mails = State(sent), []
        monkeypatch.setenv("JOB_RESULTS", results)
        monkeypatch.setenv("PUBLIC_OFFERS_URL", "https://example.invalid/offers.json")
        monkeypatch.setenv("GITHUB_TOKEN", "t")
        monkeypatch.setattr(health, "snapshot_age", lambda now, url: age)
        monkeypatch.setattr(health, "AlertState", lambda token: state)
        monkeypatch.setattr(health.email_alerts, "_configuration",
                            lambda: type("C", (), {"sender": "a@example.invalid", "recipient": "b@example.invalid"}))
        monkeypatch.setattr(health.email_alerts, "_send_message", lambda config, mail: mails.append(mail["Subject"]))
        assert health.main(NOW) == 0
        return mails, state.written
    return go


def test_failure_mails_once_then_recovery_clears_it(run):
    mails, written = run("success failure skipped", {})
    assert mails == ["Alerte : collecte des offres à vérifier"] and set(written) == {"collection"}
    assert run("success failure skipped", written) == ([], None)
    assert run("success skipped skipped", written) == ([], None)  # A closed window proves nothing.
    mails, written = run("success success success", written, age=timedelta(minutes=1))
    assert mails == ["Collecte des offres rétablie"] and written == {}


def test_announced_closure_is_not_a_lasting_failure(tmp_path):
    closed = {"A": {"status": "stale", "closed_until": "2027-01-04"}}
    path = tmp_path / "failures.json"
    build.record_source_failures(closed, NOW, path)
    assert build.record_source_failures(closed, NOW + timedelta(days=2), path) == []
    # Still down after the announced date: the 24-hour count starts then.
    reopening = datetime(2027, 1, 5, 12, tzinfo=timezone.utc)
    assert build.record_source_failures(closed, reopening, path) == []
    assert build.record_source_failures(closed, reopening + timedelta(days=1), path) == ["A"]


@pytest.mark.parametrize("notice", [
    "<p>Notre site de recrutement est temporairement fermé du 18 décembre {0} au 4 janvier {1} inclus.</p>",
    "<p>Our careers website will be temporarily closed from 18 December {0} to 4 January {1}, inclusive.</p>",
])
def test_dated_closure_notice_is_recognised_until_its_last_day(notice):
    year = datetime.now(timezone.utc).year
    current = build.jobs._announced_closure(notice.format(year, year + 1))
    assert current.closed_until == f"{year + 1}-01-04"
    assert build.jobs._announced_closure(notice.format(year - 2, year - 1)) is None
    assert build.jobs._announced_closure("<p>Cette application est en cours de maintenance.</p>") is None


def test_closed_rss_source_reports_the_reopening_date(monkeypatch, tmp_path):
    year = datetime.now(timezone.utc).year + 1
    page = f"<!DOCTYPE html><html><p>fermé du 18 décembre {year - 1} au 4 janvier {year} inclus</p></html>"
    response = type("Response", (), {"content": page.encode(), "raise_for_status": lambda self: None})()
    monkeypatch.setattr(build.jobs.requests, "get", lambda *args, **kwargs: response)
    monkeypatch.setattr(build.jobs, "CACHE_PATH", tmp_path / "cache.json")
    monkeypatch.setattr(build.jobs, "_source_job_cache", {})
    monkeypatch.setattr(build.jobs, "_load_source_job_cache", lambda: None)
    _, check, _ = build.jobs._collect_source("Amundi", build.jobs._career_rss_jobs, ("Amundi", "jobs.amundi.com", (1,)), True)
    assert check["status"] == "error" and check["closed_until"] == f"{year}-01-04"


@pytest.mark.parametrize("flag", ["maintenance", "isolated_page"])
def test_employer_maintenance_and_single_page_are_not_source_failures(tmp_path, flag):
    checks = {"A": {"status": "stale", flag: True}, "B": {"status": "stale"}}
    path, runs = tmp_path / "failures.json", tmp_path / "runs.json"
    build.record_source_failures(checks, NOW, path)
    assert build.record_source_failures(checks, NOW + timedelta(days=2), path) == ["B"]
    assert [build.record_source_flapping(checks, runs) for _ in range(3)][-1] == ["B"]


def test_only_one_failed_page_beside_verified_offers_is_isolated():
    error = build.jobs._PartialSourceError
    assert error(["offer"], ["u1"]).isolated_page
    assert not error([], ["u1"]).isolated_page  # Nothing verified: the connector may be broken.
    assert not error(["offer"], ["u1", "u2"]).isolated_page
    assert not error(["offer"], ["u1"], search_failures=1).isolated_page


@pytest.mark.parametrize("error,flag", [
    (build.jobs._SourceMaintenanceError("maintenance"), "maintenance"),
    (build.jobs._PartialSourceError(
        [build.jobs.Opportunity("Intern", "A", "Paris", "Stage", "https://a.invalid/1", "", 1)],
        ["https://a.invalid/2"]), "isolated_page")])
def test_collection_marks_the_check(monkeypatch, tmp_path, error, flag):
    monkeypatch.setattr(build.jobs, "CACHE_PATH", tmp_path / "cache.json")
    monkeypatch.setattr(build.jobs, "_source_job_cache", {})
    monkeypatch.setattr(build.jobs, "_load_source_job_cache", lambda: None)
    def loader():
        raise error
    _, check, _ = build.jobs._collect_source("A", loader, (), True)
    assert check[flag] is True and check["status"] in {"error", "stale"}
