"""Presentation of the new-offer email: subject, plain text and HTML.

Email clients shape the markup: Outlook ignores rounded corners and max-width,
many clients block images until asked, and Gmail cuts messages above 102 KB.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from email.message import EmailMessage
from html import escape

SITE_URL = "https://caruanatheo-beep.github.io/Internships-Offres/"
RECENT_URL = SITE_URL + "?tri=recent"
# Gmail clips at 102 KB; the page frame and the closing link need a margin.
MAX_CARDS_BYTES = 80_000
_MONTHS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet",
           "août", "septembre", "octobre", "novembre", "décembre")
_UNKNOWN = {"", "non précisé", "non indiqué"}
_FONT = "font-family:'Segoe UI',Arial,Helvetica,sans-serif;"


@dataclass
class Entry:
    title: str
    company: str
    place: str
    facts: list[str]
    date_text: str
    url: str
    logo: str
    paris: bool
    other_urls: list[str] = field(default_factory=list)


def _text(job: object, name: str, limit: int) -> str:
    value = " ".join(str(getattr(job, name, "") or "").split())
    if value.casefold() in _UNKNOWN:
        return ""
    return value if len(value) <= limit else value[:limit - 1].rstrip() + "…"


def _place(value: str) -> str:
    """« Porto, District de Porto · Portugal » → « Porto, Portugal »; long lists are shortened."""
    names = []
    for part in value.split(" / "):
        city, _, country = part.partition(" · ")
        if country:
            city = city.split(",")[0].strip()
            part = city if country == "France" else f"{city}, {country}"
        names.append(part.strip())
    if len(names) == 1:
        return names[0]
    # The section promises Paris: never leave it among the « autres ».
    names = sorted((name.split(",")[0] for name in names), key=lambda name: name != "Paris")
    return ", ".join(names[:3]) + (f" et {len(names) - 3} autre{'s' if len(names) > 4 else ''}" if len(names) > 3 else "")


def _date(value: str, today: date) -> str:
    try:
        day = date.fromisoformat(value[:10])
    except ValueError:
        return value
    number = "1er" if day.day == 1 else str(day.day)
    return f"{number} {_MONTHS[day.month - 1]}" + (f" {day.year}" if day.year != today.year else "")


def _entry(job: object, today: date) -> Entry:
    from .internships import _is_paris

    source_place = _text(job, "location", 300)
    start = _text(job, "start_period", 80)
    deadline = _text(job, "deadline", 80)
    published = _text(job, "published", 40)
    logo = _text(job, "logo", 200)
    return Entry(
        title=_text(job, "title", 220) or "Offre sans titre",
        company=_text(job, "company", 120) or "Employeur non indiqué",
        place=_place(_text(job, "location_display", 300) or source_place)[:120],
        facts=[fact for fact in (
            _text(job, "kind", 60), _text(job, "family", 80),
            (start if start.casefold().startswith("dès") else f"Début : {start}") if start else "",
            f"Date limite : {deadline}" if deadline else "") if fact],
        date_text=((("Repérée le " if getattr(job, "published_inferred", False) else "Publiée le ")
                    + _date(published, today)) if published else ""),
        url=str(getattr(job, "url", "") or "").strip(),
        logo=SITE_URL + logo if re.fullmatch(r"logos/[A-Za-z0-9._-]+\.png", logo) else "",
        paris=_is_paris(source_place),
    )


def _entries(jobs: list[object], today: date) -> list[Entry]:
    """Paris first; the same post published on two sites of one employer is one entry."""
    from .internships import _canonical_company, _canonical_title

    merged: dict[tuple, Entry] = {}
    for job in jobs:
        entry = _entry(job, today)
        key = (_canonical_company(entry.company), _canonical_title(entry.title), entry.place.casefold())
        # Without a known place, two equal titles may be two different posts.
        if entry.place and key in merged:
            merged[key].other_urls.append(entry.url)
        else:
            merged[key if entry.place else (*key, entry.url)] = entry
    return sorted(merged.values(), key=lambda entry: not entry.paris)


def _plural(count: int) -> str:
    return f"{count} nouvelle{'s' if count > 1 else ''} offre{'s' if count > 1 else ''}"


def _subject(entries: list[Entry]) -> str:
    # Naming the offers also keeps Gmail from stacking unrelated alerts in one thread.
    if len(entries) == 1:
        entry = entries[0]
        title = entry.title if len(entry.title) <= 90 else entry.title[:89].rstrip() + "…"
        return f"Nouvelle offre · {entry.company} : {title}" + (f" ({entry.place})" if entry.place else "")
    companies = list(dict.fromkeys(entry.company for entry in entries))
    rest = len(companies) - 3
    return (f"{_plural(len(entries))} · " + ", ".join(companies[:3])
            + (f" et {rest} autre{'s' if rest > 1 else ''}" if rest > 0 else ""))


def _groups(entries: list[Entry]) -> list[tuple[str, list[Entry]]]:
    groups = [("Paris et Île-de-France", [entry for entry in entries if entry.paris]),
              ("Autres lieux", [entry for entry in entries if not entry.paris])]
    return [(name, members) for name, members in groups if members]


def _card(entry: Entry) -> str:
    initials = "".join(part[0] for part in entry.company.split()[:2]).upper()
    mark = escape(initials)
    if entry.logo:
        # With images blocked, the alternative text shows the initials instead.
        mark = (f'<img src="{escape(entry.logo, quote=True)}" width="36" height="36" alt="{mark}" '
                'style="display:block;width:36px;height:36px;border:0;margin:0 auto;">')
    url = escape(entry.url, quote=True)
    others = "".join(
        f' &nbsp;<a href="{escape(other, quote=True)}" class="muted" style="color:#4d5953;font-size:13px;">Autre annonce</a>'
        for other in entry.other_urls)
    return (
        '<tr><td class="card" bgcolor="#ffffff" style="padding:18px 20px;background:#ffffff;'
        'border:1px solid #dfe6e2;border-radius:12px;">'
        '<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%"><tr>'
        '<td width="44" valign="top" style="width:44px;padding-right:14px;">'
        '<table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr>'
        '<td width="44" height="44" align="center" valign="middle" bgcolor="#ffffff" '
        'style="width:44px;height:44px;background:#ffffff;border:1px solid #dfe6e2;border-radius:9px;'
        f'{_FONT}color:#165d4e;font-size:13px;font-weight:700;">{mark}</td></tr></table></td>'
        f'<td valign="top" style="{_FONT}">'
        f'<p class="muted" style="margin:0 0 3px;color:#4d5953;font-size:13px;line-height:19px;">'
        f'<strong class="ink" style="color:#252e2a;">{escape(entry.company)}</strong>'
        f'{" · " + escape(entry.place) if entry.place else ""}</p>'
        f'<p style="margin:0 0 6px;font-size:17px;font-weight:700;line-height:23px;">'
        f'<a href="{url}" class="ink" style="color:#252e2a;text-decoration:none;">{escape(entry.title)}</a></p>'
        f'<p class="muted" style="margin:0 0 12px;color:#4d5953;font-size:13px;line-height:19px;">'
        f'{" · ".join(escape(fact).replace(" ", "&nbsp;") for fact in entry.facts)}'
        f'{"<br>" if entry.facts and entry.date_text else ""}{escape(entry.date_text)}</p>'
        f'<p style="margin:0;font-size:14px;line-height:20px;"><a href="{url}" class="link" '
        f'style="color:#165d4e;font-weight:700;text-decoration:underline;">Voir l’offre</a>{others}</p>'
        '</td></tr></table></td></tr><tr><td height="10" style="height:10px;font-size:0;line-height:0;">&nbsp;</td></tr>'
    )


def _html(entries: list[Entry], preview: bool) -> str:
    groups = _groups(entries)
    rows, size, shown = [], 0, 0
    for name, members in groups:
        cards = []
        for entry in members:
            card = _card(entry)
            size += len(card.encode())
            if size > MAX_CARDS_BYTES:
                break
            cards.append(card)
        if cards and len(entries) > 1:
            rows.append(f'<tr><td style="padding:12px 2px 9px;{_FONT}"><h2 class="ink" style="margin:0;color:#252e2a;'
                        f'font-size:15px;line-height:21px;">{name} ({len(members)})</h2></td></tr>')
        rows += cards
        shown += len(cards)
        if size > MAX_CARDS_BYTES:
            break
    hidden = len(entries) - shown
    if hidden:
        rows.append(f'<tr><td class="ink" style="padding:8px 2px 12px;{_FONT}color:#252e2a;font-size:14px;line-height:21px;">'
                    f'{hidden} autre{"s" if hidden > 1 else ""} offre{"s" if hidden > 1 else ""} '
                    'à retrouver sur MarketDesk, triées par date.</td></tr>')
    heading = f"Aperçu avec {len(entries)} offre{'s' if len(entries) > 1 else ''}" if preview else _plural(len(entries))
    # Inbox preview line: what the subject does not already say.
    if len(entries) == 1:
        teaser = " · ".join([*entries[0].facts, entries[0].date_text]).strip(" ·")
    else:
        teaser = " · ".join(entry.title for entry in entries[:3])
    return (
        '<!doctype html><html lang="fr"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="color-scheme" content="light dark"><meta name="supported-color-schemes" content="light dark">'
        '<style>@media (prefers-color-scheme:dark){.page{background:#101412!important}'
        '.card{background:#1b211e!important;border-color:#34403a!important}'
        '.ink{color:#eef3f0!important}.muted{color:#aebbb4!important}.link{color:#7fd1b9!important}}</style></head>'
        '<body class="page" style="margin:0;padding:0;background:#eceef1;">'
        f'<div style="display:none;max-height:0;overflow:hidden;">{escape(teaser)}{"&#847;&zwnj;&nbsp;" * 60}</div>'
        '<table role="presentation" class="page" cellpadding="0" cellspacing="0" border="0" width="100%" '
        'bgcolor="#eceef1" style="background:#eceef1;"><tr><td align="center" style="padding:22px 12px;">'
        '<!--[if mso]><table role="presentation" width="600" cellpadding="0" cellspacing="0"><tr><td><![endif]-->'
        '<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" '
        'style="max-width:600px;text-align:left;">'
        f'<tr><td style="padding:0 2px 14px;{_FONT}">'
        '<table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr><td style="padding-right:9px;">'
        f'<img src="{SITE_URL}icon-192.png" width="26" height="26" alt="" style="display:block;border:0;border-radius:6px;"></td>'
        f'<td style="{_FONT}"><a href="{SITE_URL}" class="ink" style="color:#252e2a;font-size:16px;font-weight:700;'
        'text-decoration:none;">MarketDesk</a></td></tr></table>'
        f'<h1 class="ink" style="margin:16px 0 0;color:#252e2a;font-size:25px;line-height:31px;">{heading}</h1></td></tr>'
        + "".join(rows) +
        '<tr><td style="padding:8px 0 4px;"><table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr>'
        f'<td bgcolor="#165d4e" style="background:#165d4e;border-radius:9px;padding:11px 18px;{_FONT}">'
        f'<a href="{RECENT_URL}" style="color:#ffffff;font-size:14px;font-weight:700;text-decoration:none;">'
        'Voir toutes les offres</a></td></tr></table></td></tr>'
        '</table><!--[if mso]></td></tr></table><![endif]--></td></tr></table></body></html>'
    )


def _plain(entries: list[Entry], preview: bool) -> str:
    lines = [f"{'Aperçu : ' if preview else ''}{_plural(len(entries))}", ""]
    for name, members in _groups(entries):
        if len(entries) > 1:
            lines += [f"{name.upper()} ({len(members)})", ""]
        for entry in members:
            lines += [entry.title, entry.company + (f" · {entry.place}" if entry.place else "")]
            lines += [line for line in (" · ".join(entry.facts), entry.date_text) if line]
            lines += [entry.url, *(f"Autre annonce : {url}" for url in entry.other_urls), ""]
    return "\n".join([*lines, f"Toutes les offres : {RECENT_URL}"])


def build_message(jobs: list[object], recipient: str, sender: str, *, preview: bool = False,
                  today: date | None = None) -> EmailMessage:
    entries = _entries(jobs, today or date.today())
    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = ("Aperçu · " if preview else "") + _subject(entries)
    message.set_content(_plain(entries, preview))
    message.add_alternative(_html(entries, preview), subtype="html")
    return message
