"""Offers silently lost before the December 2026 audit, with synthetic records only."""
from types import SimpleNamespace

import pytest

from internships_project import internships as m

URL = "https://careers.societegenerale.com/en/job-offers/x"


@pytest.mark.parametrize("title,kind", [
    ("2027 | EMEA | Paris | FICC & Equities (Sales & Trading) | Seasonal/OffCycle", "Stage"),
    ("Equity Capital Markets, Placement Analyst, Dubai 2027", "Stage"),
    ("Trader Assistant (Working Student)", "Stage"),
    ("Junior FX Trader", "Graduate"), ("Junior Quantitative Researcher", "Graduate"),
    ("Foreign Exchange Entry-Level Analyst", "Graduate"),
    ("Algorithm Developer (Quant Research & Trading) - 2027 Grads", "Graduate"),
    ("2027 Asset Management Investments - Equities - Analyst Training Program", "Graduate"),
])
def test_contract_wordings_are_recognised(title, kind):
    assert m._kind(title) == kind and m._market_relevant(title)


@pytest.mark.parametrize("title", ["Senior Trader", "Lead Junior Trader Coach", "Trader", "Quantitative Researcher"])
def test_experienced_or_unmarked_roles_stay_out(title):
    assert m._kind(title) is None


@pytest.mark.parametrize("title", [
    "Analyste Risque Marchés", "Primaire Compte Propre", "Analyste Risque de Contrepartie",
    "Equities Financial Engineering–Marketing", "Werkstudent Börsenderivate"])
def test_desk_wordings_are_recognised(title):
    assert m._market_relevant(title)


def test_missing_place_never_hides_an_offer():
    job = m._opportunity("Debt Capital Markets Trainee in Korea", "Société Générale", "", "Internship", URL, "")
    assert job.location == "Non précisé" and m._eligible_offer(job)
    assert m._deduplicate_opportunities([job]) == [m.replace(job, start_period=job.start_period)]
    job = m._opportunity("VIE Equity Research (London)", "ODDO BHF", "", "VIE", URL, "")
    assert job.location == "Londres, Royaume-Uni"


def test_link_entities_are_decoded():
    job = m._opportunity("Stage Sales", "HSBC", "Paris", "Stage",
                         "https://apply.careers.hsbc.com/job/PARIS-d&apos;affaires/1/", "")
    assert job.url == "https://apply.careers.hsbc.com/job/PARIS-d'affaires/1/"


@pytest.mark.parametrize("text,expected", [
    ("un stage de 6 mois à partir de fin janvier 2027", "janvier 2027"),
    ("6 mois à compter du 16 février 2027", "16 février 2027"),
    ("à compter du mois d'Avril 2027", "Avril 2027"),
    ("Votre stage débuterait en janvier 2027", "janvier 2027"),
    ("start date for the Internship will be April 2027", "April 2027"),
    ("Start date: Thursday 16 September 2027", "16 September 2027"),
])
def test_start_wordings(text, expected):
    assert m._start_period(text) == expected


def _serve(monkeypatch, pages):
    calls = []
    def post(url, json, **kwargs):
        calls.append(json)
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: pages[len(calls) - 1])
    monkeypatch.setattr(m.requests, "post", post)
    return calls


def _item(number):
    return {"title": f"Stage - Assistant Trader {number}", "brand": ["Natixis CIB France"], "contract": ["Stage"],
            "localisation": "Paris", "date": "2026-12-01", "description": "<p>à partir de fin janvier 2027</p>",
            "link": {"url": f"/job/trader-{number}"}, "postulate_link": {"url": ""}}


def test_bpce_search_reads_every_page(monkeypatch):
    calls = _serve(monkeypatch, [{"data": {"total": 2, "items": [_item(n)]}} for n in (1, 2)])
    found = m._bpce_open_data_jobs()
    assert [(j.url, j.location, j.start_period, j.published) for j in found] == [
        (f"https://recrutement.bpce.fr/job/trader-{n}", "Paris", "janvier 2027", "2026-12-01") for n in (1, 2)]
    assert [call["from"] for call in calls] == ["0", "1"]


@pytest.mark.parametrize("page", [{}, {"data": {"total": 0, "items": []}}, {"data": {"total": 3, "items": []}}])
def test_bpce_outage_is_an_error_not_an_empty_source(monkeypatch, page):
    _serve(monkeypatch, [page])
    with pytest.raises(ValueError):
        m._bpce_open_data_jobs()


def test_jobteaser_accepts_every_public_language():
    uid = "7bf102dc-893e-4a11-947f-de7ffce0384a"
    job = m._jobteaser_from_sitemap_url(
        f"https://www.jobteaser.com/en/job-offers/{uid}-dws-group-2027-summer-internship-equity-sales-frankfurt")
    assert (job.company, job.location) == ("DWS", "Frankfurt")
    assert m._jobteaser_from_sitemap_url(
        f"https://www.jobteaser.com/de/job-offers/{uid}-commerzbank-ag-trainee-capital-markets").company == "Commerzbank"


@pytest.mark.parametrize("company", ["Crédit Mutuel / CIC", "La Française"])
def test_maintenance_page_is_named_as_such(monkeypatch, company):
    page = "<p>Cette application est en cours de maintenance.</p>"
    monkeypatch.setattr(m.requests, "get", lambda *a, **k: SimpleNamespace(
        raise_for_status=lambda: None, text=page, content=page.encode(), status_code=200, headers={}))
    with pytest.raises(ValueError, match="en maintenance"):
        m._career_page_jobs(company, m.CAREER_LISTINGS[company])


def test_every_jobteaser_employer_has_a_bundled_logo():
    missing = [name for name in dict.fromkeys(m.JOBTEASER_EMPLOYERS.values())
               if not (m.COMPANY_LOGO_DIR / f"{m.COMPANY_ICON_HOSTS.get(m._canonical_company(name))}.png").is_file()]
    assert not missing
